# Task 61 recovery2: a second boot's 1 Hz memory record

`memwatch.log` is the watchdog's 1 Hz record of the engine boot that started
**2026-09-22 09:45:52** and ran to **15:23:36** — 4,209 lines. It is a
DIFFERENT boot from the one already under `../recovery/`, whose record
(`memwatch-through-stop.log`, 414 lines) starts 08:49:14 and ends 09:22:27.
Neither is a prefix of the other.

It was recovered from `/dev/shm/hexapod-task61/recovery2/` on 2026-09-26, four
days after it was written, while sweeping that tmpfs. It had never been
committed, and the sweep's criterion is what surfaced it: the directory's
newest mtime (15:23:36) was LATER than the last commit touching `bench/61/`
(11:00:03), which is the test for "this holds something that was never kept".

**Why it is worth keeping.** CLAUDE.md's rule for a model load on a GB10 says
the host-memory cost "is read from the 1 Hz record of a previous load of that
shape", and that the 42.4 GiB transient phase is "unnamed until a load with its
log on disk". This is such a log: the `driver=` column goes 3,272 MiB to 95,265
MiB and `avail=` 116,575 to 18,084 MiB across the load.

The container log that sat beside it was NOT committed. An engine's container
log can carry request text, and a grep for three key names returning zero over
3,000 lines is not a proof of absence — that is the one-spelling-is-not-a-search
fault. It remains at
`/dev/shm/hexapod-task61/recovery2/archive/qwen38-flash-20260922T152333-container.log`
and needs a privacy read before anyone commits it.
