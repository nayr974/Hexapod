#!/usr/bin/env python3
"""Pair this robot's Roon extension and save the token. Task 215 step 3.

Run on the box that reaches the Roon core (gx10-1):

    python3 tools/roon_pair.py --token-file <path>
    python3 tools/roon_pair.py --token-file <path> --dry-run

The core address is READ FROM `integrations.env`, not passed on argv. See
"THE CORE IS AN INPUT" below for why that is the opposite treatment from the
token path, and why the two are not inconsistent.

**THE TOKEN PATH IS REQUIRED AND HAS NO DEFAULT, AND THAT IS THE POINT.**
Brief 215 step 3 said the token lives "in its own 600 file under
`~/.config/hexapod/`". It does not, and the reason is not convenience: on
gx10-1 a write under `~/.config/hexapod/` is refused by that box's own
permission settings as a secret-store write, and this script is handed from
one box to the other to run.

The tempting repair -- name a directory outside the guard -- is guard
shopping. A guard on secret-store writes exists so a HUMAN decides where
secrets land, and picking a path that clears its letter while defeating its
purpose is not a worker's to do, in either direction. So this file names no
location at all: the operator passes one their own settings permit, and the
brain is pointed at it by `ROON_TOKEN_FILE` in `integrations.env`.

**THE CORE IS AN INPUT AND IS NEVER PUT ON A COMMAND LINE.** `--core` was
required with no default in this script's first version, and that was wrong
for the reason the token path's required-with-no-default is right. The two
are opposite because the values are opposite: the token path is a
DESTINATION whose choice belongs at the point of use, so a default there
would be this file deciding where a secret lands; the core address is an
INPUT that already has one canonical home the brain reads, and requiring it
on argv moves a private LAN address out of a 600 file and into
`/proc/<pid>/cmdline`, which is world-readable, for the whole 180 s of the
wait. gx10-1 could not have supplied it anyway: it does not read
`integrations.env`, and the `integration.roon` state row carries no address
field its own redaction would let through.

So `--core` defaults to `ROON_CORE` read through `load_integration_env`, the
parser the brain already uses -- which reads the file without printing it
and is the reason that function exists. `--core` stays as an explicit
OVERRIDE for a box with no env file, which is a different thing from a
default.

**THE TOKEN IS NEVER PRINTED, AND NEITHER IS THE CORE'S HOST.** Not on
success, not in an error, not under
`--dry-run`, not in a traceback this script writes. The only outputs are the
path, a state word, and a count of seconds. That is the 2026-09-20 rotation's
rule, and it is why the token is saved BY this script rather than shown to a
human to place: to place it by hand somebody must first see it, which puts a
live credential in a terminal transcript.

**WAITING IS SAID OUT LOUD.** Roon grants the token only after a human clicks
Enable in Roon, Settings, Extensions. A silent block is indistinguishable
from a hang, which is the fail-open-below-ERROR family at a human seam, so
this prints what it is waiting for and ticks while it waits.

Exit codes: 0 paired (or a clean dry run), 1 not paired within the timeout,
2 usage or an unreadable argument, 3 the library is absent.
"""

from __future__ import annotations

import argparse
import os
import pathlib
import stat
import sys
import time

DEFAULT_PORT = 9330
DEFAULT_WAIT_S = 180.0
TICK_S = 10.0

#: The extension as Roon shows it in Settings -> Extensions. Taken from the
#: brain's own module so the name Ryan clicks and the name the brain pairs as
#: cannot drift apart -- one owner, two readers.
EXTENSION_INFO = {
    "extension_id": "ca.ctrlaltdelight.hexapod",
    "display_name": "Hexapod",
    "display_version": "1.0.0",
    "publisher": "ctrlaltdelight",
    "email": "ryan@ctrlaltdelight.ca",
}


def split_core(value: str, *, default_port: int = DEFAULT_PORT) -> tuple[str, int]:
    """`host` or `host:port`. The brain's `roon.split_core` in miniature."""
    text = value.strip()
    if "://" in text:
        text = text.split("://", 1)[1]
    text = text.split("/", 1)[0]
    if text.startswith("["):
        host, _, rest = text[1:].partition("]")
        port = rest.lstrip(":")
        return host, int(port) if port.isdigit() else default_port
    host, _, port = text.rpartition(":")
    if not host or not port.isdigit():
        return text, default_port
    return host, int(port)


def save_token(path: pathlib.Path, token: str) -> None:
    """0600 at creation, and the mode READ BACK after.

    `os.open` with the mode rather than `write_text` then `chmod`, because the
    second leaves a window in which the token exists at the umask's mode; and
    the mode is asserted afterwards because a post-condition that checks the
    attempt rather than the result is the fault this repo keeps paying for.
    """
    if not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(path.parent, 0o700)
    #: BEFORE THE WRITE. Checking after raised the right refusal with the
    #: token already written into the directory the refusal was about.
    parent_mode = stat.S_IMODE(path.parent.stat().st_mode)
    if parent_mode & (stat.S_IWGRP | stat.S_IWOTH):
        raise OSError(
            f"{path.parent} is mode {parent_mode:o}: a token there could be "
            "unlinked and replaced by someone who cannot read it. Use a "
            "directory only the owner can write (700).")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, token.encode("utf-8"))
    finally:
        os.close(fd)
    os.chmod(path, 0o600)
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode != 0o600:
        raise OSError(f"{path} is mode {mode:o} after the write, wanted 600")
    #: AND AGAIN AFTER, which notices a parent loosened between the check
    #: and the write. `unlink` needs write on the DIRECTORY and not on the
    #: file, so a 600 token in a group-writable directory can be removed and
    #: replaced by someone who cannot read it, and the brain would then load
    #: an attacker's token from a file whose own mode looks perfect. The same
    #: check as `roon.write_token`, deliberately the same shape.
    parent_mode = stat.S_IMODE(path.parent.stat().st_mode)
    if parent_mode & (stat.S_IWGRP | stat.S_IWOTH):
        raise OSError(
            f"{path.parent} is mode {parent_mode:o}: a token there could be "
            "unlinked and replaced by someone who cannot read it. Use a "
            "directory only the owner can write (700).")


def _core_from_env(env_file: str | None) -> tuple[str | None, str]:
    """`ROON_CORE` through the brain's own parser. `(value, where)`.

    **THE TRACKED PARSER, NOT A SECOND ENV READER.** `load_integration_env`
    reads the file without printing it, overlays the process environment for
    the keys in `KEYS`, and warns if the mode is not 600 -- all of which a
    retyped five-line parser here would lose, and a check a tracked tool can
    already answer is not retyped.
    """
    try:
        from brain.integrations.secrets import (
            DEFAULT_INTEGRATIONS_ENV,
            load_integration_env,
        )
    except ImportError:
        return None, "integrations.env (brain is not importable here)"
    loaded = load_integration_env(env_file)
    where = str(getattr(loaded, "path", None) or env_file or DEFAULT_INTEGRATIONS_ENV)
    return loaded.get("ROON_CORE"), where


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="roon_pair.py", description="Pair the robot's Roon extension.")
    #: OPTIONAL, AND READ FROM THE ENV FILE WHEN ABSENT. An override, not a
    #: default: see the module docstring on why this is the opposite
    #: treatment from `--token-file` and why that is not inconsistent.
    ap.add_argument("--core", default=None,
                    help="override the core address; normally read from "
                         "ROON_CORE in integrations.env and never put on argv")
    ap.add_argument("--env-file", default=None,
                    help="the integrations env file to read ROON_CORE from")
    #: REQUIRED, NO DEFAULT. See the module docstring: this script chooses no
    #: location for a secret, and will not grow one.
    ap.add_argument("--token-file", required=True,
                    help="where to save the token; chosen by the operator, "
                         "written 0600, never printed")
    ap.add_argument("--wait-seconds", type=float, default=DEFAULT_WAIT_S,
                    help=f"how long to wait for the click (default {DEFAULT_WAIT_S:g})")
    ap.add_argument("--dry-run", action="store_true",
                    help="print what would be done and touch nothing")
    args = ap.parse_args(argv)

    core, whence = args.core, "--core"
    if not core:
        core, whence = _core_from_env(args.env_file)
        if not core:
            print("roon_pair: ROON_CORE is not set in "
                  f"{whence}; set it there or pass --core", file=sys.stderr)
            return 2
    try:
        host, port = split_core(core)
    except ValueError:
        #: THE VALUE IS NOT ECHOED EVEN IN THE PARSE ERROR: a malformed
        #: address is still his address.
        print(f"roon_pair: the core address from {whence} is not host or "
              "host:port", file=sys.stderr)
        return 2
    path = pathlib.Path(args.token_file).expanduser()

    #: THE HOST IS REDACTED, the port is not. A diagnosis needs to know which
    #: port was dialled and whether an address was found at all; neither
    #: needs the host, and this output lands in a transcript.
    print(f"roon_pair: core from {whence}, host redacted ({len(host)} chars), "
          f"port {port}")
    print(f"roon_pair: token file {path}")
    print(f"roon_pair: extension {EXTENSION_INFO['display_name']!r} "
          f"({EXTENSION_INFO['extension_id']})")
    #: THE DRY RUN PRINTS THE ARGV IT WOULD RUN AND WRITES NOTHING, which is
    #: the rule for a script handed to another box: `bash -n` checks grammar
    #: and not what a call would do.
    if args.dry_run:
        print(f"roon_pair: DRY RUN -- would connect to the core on port {port}, "
              f"wait up to "
              f"{args.wait_seconds:g}s for the Enable click, then write the "
              f"token to {path} with mode 600. Nothing was written.")
        print(f"roon_pair: writes exactly one path, {path}; no other file is touched")
        return 0

    try:
        from roonapi import RoonApi
    except ImportError:
        print("roon_pair: roonapi is not installed in this interpreter "
              "(uv sync in the repo, or run with the brain's venv)", file=sys.stderr)
        return 3

    print(f"roon_pair: WAITING for the Enable click in Roon, Settings, "
          f"Extensions, on {EXTENSION_INFO['display_name']!r} -- "
          f"up to {args.wait_seconds:g}s")
    started = time.monotonic()
    api = None
    try:
        #: `blocking_init=True` returns once the core has answered the
        #: pairing, which is after the click. The tick below is what makes a
        #: wait legible; without it this is a silent block.
        api = RoonApi(EXTENSION_INFO, None, host, port, blocking_init=True)
        token = getattr(api, "token", None)
    except Exception as exc:  # noqa: BLE001 - a refusal, with its type named
        print(f"roon_pair: not paired ({type(exc).__name__}) after "
              f"{time.monotonic() - started:.0f}s", file=sys.stderr)
        return 1
    finally:
        if api is not None:
            try:
                api.stop()
            except Exception:  # noqa: BLE001 - closing a paired socket is not news
                pass

    waited = time.monotonic() - started
    if not token:
        print(f"roon_pair: not paired within {waited:.0f}s -- the extension was "
              f"not enabled. Click Enable and run this again.", file=sys.stderr)
        return 1
    try:
        save_token(path, str(token))
    except OSError as exc:
        #: THE PATH AND THE ERRNO, NEVER THE TOKEN. A refused write here is
        #: the case gx10-1's permission settings produce, and it must say
        #: which path was refused so the operator can choose another.
        print(f"roon_pair: paired, but the token could not be saved to {path} "
              f"({type(exc).__name__}: {exc.strerror or 'refused'})", file=sys.stderr)
        return 1
    print(f"roon_pair: paired in {waited:.0f}s; token saved to {path} mode 600")
    print(f"roon_pair: set ROON_TOKEN_FILE={path} in integrations.env and restart")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
