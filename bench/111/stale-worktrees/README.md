# DO NOT APPLY THESE PATCHES

They are a **record**, not a candidate. Applying `111a.patch` or `111m.patch` to
main would **strip the swallowed-exception instrument** — their `brain/app.py`
predates `2d62f8f2` (2026-09-28) by two days and carries none of
`_record_swallow`, `build_swallowed_exception_row`, `swallow_sha8`,
`_started_mono` or the four call sites, and their `row_keys.py` lacks the
matching ~280 lines of `SWALLOWED_*` constants. It would also drop task 112
C.7.2's `dropped` field on the ambient health block. Applying `e9v2.patch`
would strip task 111 D.1's `pose=pose` from `ObjectsStage` in
`perception/tick.py`.

## What these are

Four `/dev/shm` worktrees were abandoned around 2026-09-26 holding 32
uncommitted files. A sweep was ruled on the report that all their branches were
merged — true of the COMMITS, and not of the WORKING TREES.
`git worktree remove` refused, the sweep stopped, and the diffs were preserved
here (`52fdbc0c`) before anything was decided.

## And then the alarm turned out to be false

Every one of the 32 files is DEAD: its content is already in HEAD. Established
by comparing each live worktree FILE against `git show HEAD:<path>` — not the
patch against its own base, which only says what changed relative to 09-26 and
nothing about whether the content survived. 20 of 31 tracked files were
byte-identical to HEAD; for the other 11, all 58 lines present in the worktree
and absent from HEAD were read individually, and each is an older form of a line
HEAD has since extended. Worktree content is a strict subset of HEAD.

The four threads all landed: `4c4c2969` (task 111 D.5, the model-lock check),
`d5060648` (the 106 D.4 pause residual), `aa457ea7` (task 111 E.9, the motion
presence gate), and `2d62f8f2` (the swallow row — what HEAD has that 111a and
111m lack).

`e9v2-untracked-test_perception_motion_presence_gate.py`, 741 lines, was
reported at the time as a complete test existing in no commit anywhere. **That
was wrong.** It is byte-identical to `HEAD:tests/rules/test_perception_motion_presence_gate.py`,
landed in `aa457ea7` on 2026-09-26 — the same day the worktree was abandoned.
"Untracked in that worktree" and "in no commit" are different facts; the
worktree never caught up with its own branch.

DEAD here means "this content is in HEAD", by comparison. It does not mean HEAD
is green; that is the four-gate receipt on `2d62f8f2` and gx10-2's on
`eed975e9`.

## Why it is kept anyway

Because the version where the alarm is real happened two days earlier, on
2026-09-26, when a sweep removed 31 where its dry run said 29 and took two held
container logs with it. Here the sweep was stopped by git where our own
criterion said go, the ruling was remade on `git status --porcelain` per
worktree, 4,760 lines were preserved, every surviving line was read, and the
answer was that nothing had ever been at risk. That is what a false alarm costs
when it is handled properly, and it is cheap.
