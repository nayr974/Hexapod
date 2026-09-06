#!/usr/bin/env python3
"""Task 10 Part B.2 -- the third-host `/robot` probe. Stdlib only.

Why stdlib and not `websockets.connect`: this runs on the ROBOT (the third
host: a different machine from gx10-1, already reachable over ssh), where the
app venv's `websockets` is not on `python3`'s path -- and, more importantly,
because the two refusal shapes are only distinguishable at the wire.

    pre-accept refusal   (voice, /v1/realtime)  ->  HTTP/1.1 403 Forbidden
    post-accept refusal  (body,  /robot)        ->  HTTP/1.1 101, then a close
                                                     frame carrying code 4401

`websockets` reports the first as `InvalidStatus` and the second as a
successful connect followed by `ConnectionClosedError`; a raw socket just
prints both. `/robot` must be the second shape -- that is the contract
(`docs/contracts/body-protocol-v1.md` section 1, pinned by
`tests/contract/test_body_protocol_v1.py::`
`test_an_unauthorized_socket_is_closed_with_4401_and_no_frame`).

No token value is ever printed, and none is ever passed on a command line
(which would put it in the ssh command and in the caller's shell history).
`--token-from PATH` reads `REACHYD_TOKEN=` out of an .env file on the machine
the probe runs on and reports only its length.

Usage, from gx10-1:

    # (a) NEGATIVE: bare connect from the robot, no credential
    ssh -i "$RRROBOT_SSH_KEY" pollen@10.0.0.43 python3 - < \\
        bench/10/partB/bare_connect_probe.py

    # (b) POSITIVE: same host, one flag apart, token read on the far side
    ssh -i "$RRROBOT_SSH_KEY" pollen@10.0.0.43 \\
        "python3 - --token-from /venvs/apps_venv/lib/python3.11/.env" < \\
        bench/10/partB/bare_connect_probe.py

Expected once BRAIN_TOKEN is set and the brain has been restarted (phase 2):

    (a)  status: HTTP/1.1 101 Switching Protocols
         close:  code 4401  (no frame received first)
         VERDICT: refused post-accept with 4401 -- contract shape, as required

    (b)  status: HTTP/1.1 101 Switching Protocols
         no close frame; first bytes: 81...   (a converge frame: mood/mute/...)
         VERDICT: accepted

Exit status: 0 if the observed shape matched `--expect` (default `refused`,
or `accepted` when `--token-from` is given), 1 otherwise.
"""

from __future__ import annotations

import argparse
import base64
import os
import re
import socket
import sys

DEFAULT_HOST = "10.0.0.42"   # gx10-1, enP7s7 (body/env/overrides.env)
DEFAULT_PORT = 18792         # brain/src/brain/app.py:48, DEFAULT_PORT
DEFAULT_PATH = "/robot"


def read_token(path: str) -> str:
    """`REACHYD_TOKEN=` out of an .env file. The value is never printed."""
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            m = re.match(r"^\s*REACHYD_TOKEN\s*=\s*(.*?)\s*$", line)
            if m:
                return m.group(1)
    raise SystemExit(f"no REACHYD_TOKEN line in {path}")


def probe(host: str, port: int, path: str, token: str | None,
          timeout: float) -> tuple[str, int | None, bytes]:
    """Return (status line, close code or None, the first bytes after the head)."""
    request = [
        f"GET {path} HTTP/1.1",
        f"Host: {host}:{port}",
        "Upgrade: websocket",
        "Connection: Upgrade",
        "Sec-WebSocket-Key: " + base64.b64encode(os.urandom(16)).decode(),
        "Sec-WebSocket-Version: 13",
    ]
    if token:
        request.append(f"Authorization: Bearer {token}")
    blob = ("\r\n".join(request) + "\r\n\r\n").encode()

    sock = socket.create_connection((host, port), timeout)
    try:
        sock.settimeout(timeout)
        sock.sendall(blob)
        data = sock.recv(4096)
        head, _, rest = data.partition(b"\r\n\r\n")
        status = head.split(b"\r\n")[0].decode(errors="replace")
        if not rest:
            try:
                rest = sock.recv(64)
            except socket.timeout:
                rest = b""
        # An unmasked server frame: 0x88 is FIN|close, and for a close frame
        # the first two payload bytes are the code, big-endian. 4401 == 0x1131.
        if rest[:1] == b"\x88" and len(rest) >= 4:
            return status, int.from_bytes(rest[2:4], "big"), rest
        return status, None, rest
    finally:
        sock.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default=DEFAULT_HOST)
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--path", default=DEFAULT_PATH)
    ap.add_argument("--timeout", type=float, default=5.0)
    ap.add_argument("--token-from", metavar="ENVFILE",
                    help="read REACHYD_TOKEN out of this .env and present it as "
                         "`Authorization: Bearer`. The value is never printed and "
                         "never appears on a command line.")
    ap.add_argument("--expect", choices=("refused", "accepted", "either"),
                    help="default: `accepted` with --token-from, else `refused`")
    args = ap.parse_args(argv)

    token = read_token(args.token_from) if args.token_from else None
    expect = args.expect or ("accepted" if token else "refused")

    print(f"target: ws://{args.host}:{args.port}{args.path}")
    print(f"credential: {'Authorization: Bearer <masked:%d chars>' % len(token)}"
          if token else "credential: none (bare connect)")

    status, code, rest = probe(args.host, args.port, args.path, token, args.timeout)
    print(f"status: {status}")
    if code is not None:
        print(f"close:  code {code}")
    elif rest:
        print(f"no close frame; first bytes: {rest[:8].hex()}")
    else:
        print("no close frame and no data (socket idle)")

    is_101 = status.split(" ")[1:2] == ["101"]
    if code == 4401 and is_101:
        outcome, verdict = "refused", ("refused post-accept with 4401 -- "
                                       "contract shape, as required")
    elif code is not None:
        outcome, verdict = "refused", f"closed with {code}, NOT 4401 -- off contract"
    elif not is_101:
        outcome, verdict = "refused", (f"refused at the handshake ({status}) -- the "
                                       f"VOICE shape, not the contract's for /robot")
    else:
        outcome, verdict = "accepted", "accepted (101, no close frame)"
    print(f"VERDICT: {verdict}")

    if expect != "either" and outcome != expect:
        print(f"MISMATCH: expected {expect}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
