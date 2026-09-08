# gx10-2 rank 0, attempt 3 — the boot that worked

`rank0-boot.log` is a **snapshot copy** taken at 07:56Z, not the live file.

`rank0-docker.log` is still being written by the `docker logs -f` follower
while the pair serves, and is deliberately left **untracked**. gx10-1 lost
its streams at 07:30Z when a stash/rebase replaced a tracked file underneath
the process writing it, and recovered them from `/proc/<pid>/fd/1`. A file
under a live writer should not be in the index at all; committing a copy
costs nothing and removes the hazard rather than remembering to avoid it.

| file | what |
|---|---|
| `rank0-boot.log` | the boot, launch to `/health` 200, snapshot |
| `boot-samples.tsv` | 1 Hz sampler, 2,603 rows, 07:08:23–07:55:01Z |
| `watchdog.log` | the staleness watchdog: armed, heartbeats, never fired |
| `timeline.txt` | the launch command's own output |
