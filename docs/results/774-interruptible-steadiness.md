# 774 step 0: is the gist's `interruptible` steady on the current model?

Brief 774 step 0 (personality.md 2.2). On 10-02 `interruptible` agreed with itself
3 of 19 on one frame (results 132 A2, Tier B 4B), and `moment.openness_for` dropped
it. This run asks the same question of the current gist engine.

## Setup

| What | Value | Command / source |
| --- | --- | --- |
| Engine | Tier A, `qwen3.8-flash-next` on gx10-1, `127.0.0.1:18300` | `ssh ryan@192.168.88.1 'docker inspect qwen38-flash --format "{{json .Config.Cmd}}"'` |
| Live tree | `049514849eab` (gist prompt as on origin/main) | `git -C /home/ryan/Repos/Hexapod rev-parse HEAD`, recorded in the run file |
| Live gist tier at the time | `tier: "a"`, `activity_confirmed: "desk"`, `people_in_frame: 1` (21:46:32Z to 21:48:32Z) | ledger `writer='perception.gist'`, `order by id desc limit 3`, mode=ro |
| Frame | one GET of `/camera/latest.jpg`, decoded, `gist.downscale_jpeg` (640 px, q85): 49,744 B, sha256 `80823c15a24d...`, etag `"1c857636-j729060"` | run file `frame` |
| Body | live `GIST_SYSTEM`, `QUESTION`, priority 1, thinking off, max_tokens 81, JUDGING sampling from knobs (temperature 0.2, top_p 0.8, top_k 20) | `bench/774/bench_interruptible.py` |
| Run | 2026-12-03 21:50:16Z to 21:54:08Z, 38 calls per arm, one at a time | run file `started`/`ended` |
| Quiet | his newest live voice/web turn 21:14:09.031Z; age 2,162.8 s before arm 1, checked before each arm and each call; 2,399.0 s after | `turns`, `session_id='reachy' and role='user' and source in ('voice','web')`, against the box's clock in the same process |

The run command (from gx10-2's worktree):

    ssh ryan@192.168.88.1 'cd /tmp && PYTHONDONTWRITEBYTECODE=1 \
      /home/ryan/Repos/Hexapod/.venv/bin/python - --pairs 19' \
      < bench/774/bench_interruptible.py > bench/774/run-20261203T215015Z.json
    python3 bench/774/agreement.py bench/774/run-20261203T215015Z.json \
      > bench/774/agreement-20261203T215015Z.txt

The frame lived in that one process's memory and was never written to a file on
either box; no frame copy exists to delete. No turn, row or session was written:
the store was opened `mode=ro` and an engine completion carries no session.

## Arms

* **number**: the prompt as asked today (`interruptible: a number from 0 to 1 ...`).
* **word**: that line replaced by `interruptible: one of free, partly, occupied, how
  free the person looks to be interrupted right now`; everything else identical.
* **confirmed**: each of the two read through the two-consecutive confirm (a pair
  yields its value only when both reads agree, else `unknown`). No extra calls.

A pair is calls (2k, 2k+1) on the identical bytes; it agrees when both reads are
equal (132's measure). `activity` is scored the same way on the same calls.

## Result

| Arm | Reading values (38 calls) | Pairs agreeing | `activity` on the same calls |
| --- | --- | --- | --- |
| number | 0.6 x37, 0.7 x1 | **18 of 19** | 12 of 19 (desk 31, talking 7) |
| word | partly x35, occupied x2, free x1 | **16 of 19** | 14 of 19 (desk 33, talking 5) |
| confirmed number | 0.6 on 18 pairs, unknown on 1, wrong value 0 | **18 of 19** | 12 of 19 |
| confirmed word | partly on 16 pairs, unknown on 3, wrong value 0 | **16 of 19** | 14 of 19 |

All 76 calls finished `stop`. Completion tokens min/p50/max 38/44/52 (number) and
16/42/52 (word); call p50 2,646 ms and 3,256 ms. (`agreement-20261203T215015Z.txt`.)

Every arm at least matches `activity`. **The steadiest is the confirmed number arm:
18 of 19, never a wrong confirmed value.** The word arm's three disagreements each
sit on a call that also read `activity: talking` (free once, occupied twice), so the
word moved with the activity misread; the number held at 0.6 through all seven of the
number arm's `talking` reads.

## What follows for the build

* The gist's question does **not** change (the word arm did not win); `gist.py` is
  untouched and the build is brain-side only.
* Step 1 reads the number through the bands the brain already holds
  (`rows.INTERRUPTIBLE_FREE_AT` 0.7, `INTERRUPTIBLE_OCCUPIED_AT` 0.3; between them
  no reading) and confirms across two consecutive gists. On this frame (him at the
  desk, 0.6) the reading is therefore `unknown`, and step 3's busy ground comes from
  `activity: desk`, as the brief's `unknown` rule says.

## Limits

One frame, one person, one posture, one evening; 19 pairs per arm. It says the
reading is steady on identical bytes, not that it is right, and not how it moves
across frames of a real change.
