# Task 68: what grows in the engine's memory

**Box:** gx10-1. **Results:** `docs/results/68-engine-memory-growth.md`,
raw under `bench/68/gx10-1/` (small tables only; the sample files on the
box under `~/bench-archive/68/` with their sha256). Written 2026-09-22 22:08Z on
Ryan's words: "Let's do 1 first", after the engine's two watchdog stops
(results 61 and bench/66/gx10-1/CLOSEOUT.md: container anonymous memory
grew while driver memory stayed roughly flat; the owner unproven).
Starts after the task 66 closeout is pushed and the robot is in its
working state (the task 58 boot 3 engine serving, results 58).

## Goal

Name the process and the mechanism behind the growth, with a rate, before
any further bench or window: whether it grows with time or with requests,
which process holds it, and which one flag or path owns it. No engine
change is made in this task; a change is a later brief with its own arm.

## Part A: the instrument, read-only beside the serving engine

A.1 A sampler as a transient `--user` service in its own cgroup with a
ceiling and a scheduled read, one row a minute to a CSV under
`~/bench-archive/68/<stamp>/`: the box clock; the container's cgroup
`memory.current` and the `anon`, `file`, `shmem`, `kernel` and
`sock` lines of its `memory.stat` (the cgroup path from the container id,
read on the host, never `docker exec`); per host-visible engine process
(the API server, the engine core, every worker) `RssAnon`, `RssFile`,
`RssShmem` and `VmSwap` from `/proc/<pid>/status` with the pid's cmdline
head; NVIDIA driver memory used; `MemAvailable`, `MemFree`, `Cached`
and the three pressure windows; and from the engine's `/metrics` the
cumulative request count, prefix-cache queries and hits, KV usage and
the running/waiting gauges. The sampler writes nothing else and reads
nothing from the model. A.2 The sampler is driven once against a row
it must produce and once against a missing process it must report as
missing before it is trusted. A.3 The watchdog's own log for both
earlier stops, quoted: the readings at each stop and the minutes before.

## Part B: two hours under production traffic

B.1 The sampler runs two hours with the robot as it is (perception, SEV,
the warm, the appraiser and Ryan's turns all live). B.2 The read: growth
per hour of the cgroup's `anon` and of each process's `RssAnon`; the
same growth against the request count over the same rows (MiB per
request, with n and the query); which process carries the growth; and
whether `file` or `shmem` moved (the PLE table is mmapped and appears as
file pages, not anon; a rise there is not the fault). Time against
requests is decided here: a rate that persists through a quiet stretch
is time, one that flattens when requests stop is requests.

## Part C: one controlled hour

C.1 The ambient producers held through their units and settings for one
hour (perception stopped through its unit; the warm, appraiser and
proactive speech off by their existing switches; Ryan told the robot is
deaf for the hour), the sampler running, zero requests confirmed from
`/metrics`; restored after through the same units, states read back.
C.2 The same read as B.2 on that hour. If the growth continues at the
same rate with zero requests, it is time and the candidates are the
engine's own loops (the PLE offload's workers, the ZMQ queues, the
logger); if it stops, it is per request and the candidates are the
request path (the request log with `--enable-log-requests`, the usage
block with `--enable-prompt-tokens-details`, the prefix cache's hash
tables, the PLE offload's per-request gather buffers).

## Part D: the one arm the reads point to

D.1 One boot with one flag or setting removed, named from B and C, as an
announced outage on the unchanged engine otherwise, the argv diffed to
that line; then Part B's two hours repeated on it. D.2 The result: the
growth with and without, on the same rows; if it does not move, the arm
is recorded as excluded and the next candidate is the next brief, not
this one. The engine is left on whichever configuration grows less,
said as such, with the watchdog unchanged at 6/2/10 GiB.

## Rules

CLAUDE.md's, all: no `docker exec`; reads only beside the serving
engine; the sampler detached in its own cgroup with a scheduled read;
the quiet gate as worded for any restart; Ryan told before Part C's
hour and before Part D's outage; the watchdog policy unchanged
throughout (a stop during the task is a data point, recorded with the
sampler's last rows, and the engine restarted the plain way as the task
66 closeout did). Stand down after Part D's push.
