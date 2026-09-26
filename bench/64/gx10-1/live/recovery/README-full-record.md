# The committed `memwatch.log` here is a TRUNCATED SNAPSHOT

`memwatch.log` in this directory is **189 lines, ending 2026-09-22 17:14:31**.
`memwatch-full-to-2005Z.log` is the same run — byte-identical for its first 189
lines — continuing to **20:05:19, 2,209 lines**. The committed file captured 189
seconds of a run that went on for nearly three hours.

Recovered from `/dev/shm/task64-recovery-20260922T1632Z/` on 2026-09-26 while
sweeping that tmpfs; the sweep's criterion surfaced it, because the directory's
newest mtime (20:05:19) was later than the last commit touching `bench/64/`
(17:16:05).

**This is CLAUDE.md's task 58 rule, a second time**: "a log staged mid-write is
a record of the instant it was staged wearing the authority of a run." There the
file was a link server's access log staged two seconds after a line landed with
the transfer still in flight, and the committed log showed 19 file GETs against
50. Here the quantity is an engine load's memory record, and any reading taken
from the 189-line file stops before 17:14:31 while the run continued. The
verification is `head -c $(wc -c < memwatch.log) memwatch-full-to-2005Z.log |
cmp - memwatch.log`, which is silent.

The truncated file is kept rather than replaced, because it is what the results
were read from and deleting it would hide the discrepancy this note records.

The container log beside it was NOT committed: an engine's container log can
carry request text, and a grep of three key names finding zero over 3,000 lines
is not a proof of absence. It remains at
`/dev/shm/task64-recovery-20260922T1632Z/archive/qwen38-flash-20260922T200517-container.log`
and needs a privacy read first.
