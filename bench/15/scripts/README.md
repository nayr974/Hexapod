# Task 15 measurement scripts

Copied verbatim from the scratch directory they ran from. Paths are absolute
and machine-specific on purpose, so a re-run reproduces the same conditions.

| script | ran where | what |
|---|---|---|
| `nmwatch.sh` | GX10 | 5 s samples of `enP7s7`'s NM state, address and reachability -> `partA/09` |
| `pi_tcphttp.py` | robot, over `ssh ... python3 -c "$PY"` | TCP connect + HTTP round trip, 20 samples per target, raw sockets so a zoned IPv6 literal and an IPv4 literal go through identical code |
| `pingstats.py` | GX10 | p50/p95/p99 from the per-packet `time=` lines -> `partB/03`, `04` |
| `gx10_httpd.py` | GX10 | the test static server: repo `console/` on `[::]:18999`, dual stack, so one server answers both paths. Stopped by PID in `partC/09` |
| `pi_serve_start.sh` | robot | the robot's test server: 10 MB of urandom into `/tmp/bench15` (tmpfs) and `python3 -m http.server 18999 --bind ::`, printing the PID it is stopped by |
| `interf.py` | GX10 | the interference gate: last run on session `reachy` older than 90 s, and `/health` answering. Read-only on `~/.local/share/hexapod/hexapod.db` with `mode=ro` |
| `pi_link_batch.sh` | robot | Part B's link half: TCP/HTTP, 10 Hz ping, 1 Hz ping |
| `pi_wifi_batch.sh` | robot | Part B's Wi-Fi TCP/HTTP and Part C's Wi-Fi downloads |
| `pi_link_c_batch.sh` | robot | Part B's TCP/HTTP retry and Part C's link downloads |
| `gx10_link_pull.sh` | GX10 | Part C's robot -> GX10 pulls over the link |
| `run_link_partB.sh`, `run_link_partC.sh` | GX10 | the window waiters: wait for NetworkManager to re-add the address, let it settle, check the interference gate, then fire inside the 181 s window |

Nothing here modifies network state on either end. The only writes are the two
test files and the two test servers, both removed in `partC/09-cleanup.txt`.
