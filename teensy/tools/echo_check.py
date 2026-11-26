"""Check the Teensy's Ethernet link through its TCP echo server (port 7).

Two arms on one connection: small round trips (latency, byte-exact), then a
bulk block of random bytes sent and received at once (integrity under TCP
backpressure). Exits 1 on any mismatch or short read. Stdlib only.

    python teensy/tools/echo_check.py 10.0.0.48
"""

import argparse
import os
import socket
import statistics
import sys
import threading
import time


def recv_exact(sock: socket.socket, n: int) -> bytes:
    out = bytearray()
    while len(out) < n:
        chunk = sock.recv(min(65536, n - len(out)))
        if not chunk:
            raise RuntimeError(f"connection closed after {len(out)} of {n} bytes")
        out += chunk
    return bytes(out)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("host")
    parser.add_argument("--port", type=int, default=7)
    parser.add_argument("--rounds", type=int, default=200)
    parser.add_argument("--bulk-bytes", type=int, default=1024 * 1024)
    args = parser.parse_args()

    with socket.create_connection((args.host, args.port), timeout=10) as sock:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

        rtts_ms = []
        mismatches = 0
        for i in range(args.rounds):
            msg = f"ping {i:06d}\n".encode()
            t0 = time.perf_counter()
            sock.sendall(msg)
            got = recv_exact(sock, len(msg))
            rtts_ms.append((time.perf_counter() - t0) * 1000)
            mismatches += got != msg
        print(
            f"small: {args.rounds} round trips, mismatches {mismatches}, rtt ms "
            f"min {min(rtts_ms):.2f} p50 {statistics.median(rtts_ms):.2f} "
            f"max {max(rtts_ms):.2f}"
        )

        # Send from a thread while this one reads: a sender that does not read
        # deadlocks against an echo that applies backpressure.
        blob = os.urandom(args.bulk_bytes)
        sender = threading.Thread(target=sock.sendall, args=(blob,))
        t0 = time.perf_counter()
        sender.start()
        got = recv_exact(sock, len(blob))
        sender.join()
        elapsed = time.perf_counter() - t0
        identical = got == blob
        print(
            f"bulk: {len(blob)} random bytes, identical {identical}, "
            f"{len(blob) / elapsed / 1e6:.2f} MB/s each way ({elapsed * 1000:.0f} ms)"
        )

    return 0 if mismatches == 0 and identical else 1


if __name__ == "__main__":
    sys.exit(main())
