# Task 76: the Pi's disk at 91 percent (gx10-1, reads only)

Box: **gx10-1**, over the read-only path to the Pi (`ssh
pollen@10.0.0.43`). Written 2026-09-23 by the planning session after
the body 0.8.1 deploy (results 73) read `/` on the Pi at 1.3G free of
14G, 91 percent used, at 16:16:06Z.

## Why

Results 39 records that dropping `--no-deps` on a 91-percent-full disk
is how a half-installed venv happens, and wrote it as a historical
condition. It is the current condition. Every future body deploy runs
against it, and the robot's app venv is the thing at risk. Ryan's
authorisation of 2026-09-23 covers deploys to the robot; reclaiming
space there is a different act, deletes his data, and is not taken
without his word on a specific list.

## Part A: what is on the disk (reads only)

A.1. `df -h /` and any other mounted filesystems, with the time.

A.2. `du` by top-level directory under `/`, then the top twenty
entries under `/home`, `/venvs`, `/var`, `/opt`, `/tmp` and wherever the
daemon keeps apps, models and logs, each with its size in MB. Name the
owner of each large entry from what the Pi itself says (the app
installer's layout, results 37 B.1.7's 139 distributions in
`apps_venv`, the old RRRobot app and its models, journal and log
growth, pip and apt caches, old wheels, core dumps).

A.3. For each entry over 100 MB: what it is, whether anything running
references it (the current app, the daemon, a service), and the date
it was last written.

## Part B: the plan (no deletion)

B.1. A table of candidates for reclaim with size, what it is, why it is
safe or not, and what would confirm it is unreferenced; totals for
"safe on the evidence", "safe if Ryan confirms", "not safe". The
RRRobot app is installed as the fallback app and stays unless Ryan
says otherwise. Journal and cache trims that leave running things
untouched are listed separately as routine.

B.2. The line Ryan would say to approve the "safe" set, in plain words,
with the commands that would run, and the free space expected after.

B.3. APPROVED 2026-09-23 16:50Z, Ryan verbatim: "we can definitely remove the
old rrrobot app at this point." After A.3 has shown what the RRRobot
app and its models occupy and that body 0.8.1 references none of it
(the EOU model, the Coral runtime, any shared path under `/venvs` or
the daemon's app directory), remove it: by the daemon's own uninstall
or app-removal route if one exists (results 09 and 37 record how apps
are installed; use the mirror of that, never `rm` on a guess),
otherwise by removing exactly the entries A.3 attributed to it. Record
`df` before and after, the list of what was removed with sizes, and
the daemon's app list afterwards showing `body` as the only app and
running. The way back for the Pi's app is then body 0.8.0's wheel
only; the fallback app is gone by his decision and results 76 says so.
The RRRobot source clone under `~/Repos` on gx10-1 is not touched. The
other candidates in B.1 still wait for his word on the list.

## Record

`docs/results/76-pi-disk.md`; the `du` tables under `bench/76/`. No
file on the Pi is created, moved or removed by this brief except the
RRRobot app under B.3, on Ryan's word. Done means
A.1 to A.3 and B.1 to B.2 written; anything the read-only path cannot
see is named as such.
