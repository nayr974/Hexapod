# Worker conduct: a gate's end is work owed

For the worker session on each box and for every subagent it runs. The worker
session carries this section into each brief subagent's prompt, beside the
brief's path and CURRENT's queue section.

From the 2026-11-27 incident (`incidents.md`): a LIGHT gate on gx10-2 exited 1 at
about 12:19Z on a full disk. The worker session got the failure notice and neither
acted on it nor reported it. The voice was down from 15:22Z, and nine hours passed
before anyone said anything (brief 661).

1. **Every gate ends in one line.** `tools/four_gates.sh` and `tools/push_gate.sh
   --land` print, as stdout's last line,
   `GATE_END gate=<g> unit=<u> exit=<n> class=<GREEN|RED|REFUSED|VOID|NETWORK> first_red=<id|-> at=<UTC>`.
   They also write that line to a file: `<archive-dir>/gate-end.txt` for the
   receipt, and `<the worktree's git dir>/gate-end.txt` for a land.
   `arm_watcher.sh`'s notice file also carries the line. The line itself is
   produced by `tools/gate_room.sh`.
2. **A failure notice is work owed, never something to wait on.** If the line
   reads `RED`, `REFUSED`, `VOID` or `NETWORK`, or if the unit failed or was
   killed, or if a background command of your own exits non-zero, the next thing
   you do is read it and act: fix the red, make room, or re-run. You do this in
   the same turn. Nothing is waited on and nothing waits for another notice.
3. **It is reported at once.** The worker session relays the line unchanged
   (unit, exit, first red), plus one clause on what it is doing about it. It
   relays as soon as the line arrives, not at the next DONE. A subagent hands the
   line to its parent in its report and never messages the planning session
   itself (CLAUDE.md).
4. **A REFUSED at exit 86 is the disk, not the change.** That line names a
   filesystem below the gate's room floor. Only what your own tasks created
   (landed worktrees, your own bench dumps, a gate tree a killed run left behind
   under `/tmp/hg-*`) may be removed, by the deletion rule. For
   anything else, the line goes to the planning session for Ryan.
5. **A build is BUILT only after the seam set.** Before a subagent hands a build
   back as BUILT, it runs `make seams` and the build's own targeted tests, both
   green (with the uv guards and PYTHONPATH over the tree's four src dirs). The
   set is found, not listed (661b-2): `tools/seams.py` scans `tests/**/test_*.py`
   when it runs and takes every file whose own source reads the product's source
   or prompts (`ast.parse`, `inspect.getsource`, a path under a src tree,
   `prompts/` or `docs/`, a registry or census import), every contract, census
   or seam file, and the census- and SHAPE-named tests in the rest (a test of a
   `tools/` gate script runs only by id: tooling lands on its own, rule 6); it prints the
   file count and the wall time. Such a test holds a property of the whole tree,
   so a change elsewhere can turn one red while the build's own tests stay
   green. A red land on a test the selector missed is fixed by widening its
   pattern, never by naming the file. On a quiet gx10-2 on 2026-11-30 (661b-2):
   349 files, 8,376 tests, 525 s wall. The handback names both runs' counts.
   `make seams` is not a push gate and does not replace the land's `make test`.
6. **Gate and test tooling lands on its own.** From here a change to gate or
   test tooling is its own landing, never folded into a change to the robot.
   The Makefile's gate targets, `tests/conftest.py`, `tools/pytest_clock_shift*`,
   the receipt and push scripts, the nightly and the seam set are tooling; a
   span that carries any of them is FULL by path, and a robot change folded into
   it waits on that FULL receipt. Ryan's ruling at 661b ("I'd rather not wait,
   let's do the tooling runs overnight"): the robot-facing half lands LIGHT,
   and the tooling follows as its own span.
