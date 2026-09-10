# Task 27 results: the clause-serial speech schedule

Stopped on 2026-09-10 when Ryan's walking-layout decision moved the work to task 28.

---

## gx10-1 (node 1)

**Task 27 was stopped before this box ran any of it.** Ryan's decision on the
walking layout (DESIGN-SUMMARY 8.1) arrived while task 26 Part F was being
written and pushed, and task 28 superseded task 27 on this box before Part A's
first measurement was taken.

So, plainly, and because a results file that is silent about this would later
read as though the work was done:

| Part | state on gx10-1 |
|---|---|
| A — the numbers on paper | **not measured.** No re-issue TTFT samples, no 200-token decode rate, no clause render times. `bench/27/gx10-1/` does not exist. |
| B — the two-phase schedule | **not written.** No code in `brain/src/brain/gateway_voice/` beyond task 26's `strip_reasoning_tags` (a20949d); no tests beyond that commit's. |
| C, D | not reached. Nothing was run against the pair. |

There is therefore no Part A arithmetic to record and no Part B code to commit
from this box. The instruction to commit Part B "if it is written" is answered:
it was not.

**What survives, and it is not nothing.** The case FOR the clause-serial
schedule is already measured and is written up in task 26 Part F, from task 26's
own cells rather than task 27's: the voice runs at RTF 1.2587 with the GPU idle,
so a clause rendered while decode is held finishes ahead of playback; and the
concurrency penalty saturates at one reply (3,654 ms at two against 3,770 ms at
one), so it cannot be tuned around by limiting concurrency. That arithmetic does
not depend on the layout and stays true on a single box. What is missing is the
cost side — the per-clause re-issue, which gx10-2's power trace suggests is
mostly prefill — and task 28 Part E.1 measures exactly that number on the real
prefix for a different engine.

`bench/27/gx10-2/` exists and is gx10-2's to describe; nothing here speaks for it.
