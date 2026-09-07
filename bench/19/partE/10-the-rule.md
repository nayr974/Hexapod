# Task 19 Part E: the rule, applied

The brief (`docs/tasks/19-two-box-speech.md`, Part E): *"End on the local arm
unless the remote arm is better on both underruns and first audio in Part C, in
which case end on the remote arm and say so."*

Two columns decide it. Both are read out of the arms' own artefacts by
`bench/19/partC/abab/abab.py` (`abab.md`, table 1); nothing here is recomputed.

| the rule's column | source in the arm's directory | `A1-local` | `A2-local` | `B1-remote` | `B2-remote` |
|---|---|---|---|---|---|
| underruns per 100 chunks (whole arm) | `arm-extras.md` / `measure.md` (`ws-speak summary`, joined turns) | 0.39 | 0.27 | **0.25** | **0.02** |
| underruns / chunks, totals | same | 24 / 6,166 | 34 / 12,768 | 11 / 4,356 | 4 / 18,305 |
| eos -> first audio s, p50 | `arm-summary.md` (`turn_marks` chain, 10 turns) | 2.959 | 4.031 | **1.994** | **2.456** |

Pooled over each arm's two passes (`abab.md`, table 3):

| column | local (A1+A2) | remote (B1+B2) | remote - local |
|---|---|---|---|
| underruns per 100 chunks (sums, not a median of rates) | 0.31 | 0.07 | -0.24  (-78.4 %) |
| eos -> first audio s, p50 over 20 turns | 3.256 | 2.210 | -1.046 (-32.1 %) |

**The remote arm is better on both, on both passes, and pooled. The rule says
end on the remote arm.**

Applied: `make speech-remote`, exit 0 at 2026-09-07T14:14:00Z,
`bench/19/partE/00-end-state-remote.txt`. (The box had been returned to the
local arm at 14:12:05Z, `bench/19/partC/abab/end-switch-local.txt`, which was
the runner's default end state before this rule was worked through; the switch
back to remote is the decision above, not a correction of a failure.)

End state, from that file and from `systemctl --user show brain`:

    brain.service   active (running)   MainPID 3288998   since Mon 2026-09-07 14:13:58 UTC   NRestarts=0
    tier-a-vllm     active             http://127.0.0.1:8000        (this box, untouched all task)
    tier-b-vllm     inactive (dead)    -> http://10.0.0.46:8004     (gx10-2)
    tts-qwen3-vc    inactive (dead)    -> http://10.0.0.46:8013     (gx10-2)
    stt-nemo-speech failed (timeout)   -> ws://10.0.0.46:18801/v1/realtime  (gx10-2)
    robot sockets   2, on the head link
    MemFree         47,830,260 kB = 47.83 GB

`stt-nemo-speech` is `failed` and not `inactive` because the engine does not
answer SIGTERM and systemd escalates to SIGKILL at TimeoutStopSec=60; that is
the engine's doing, not the switch's, and task 21 adds the ExecStop
(docs/results/19-two-box-speech.md, B.2 and E.2).

The flip back is one command: `make speech-local` (about 2 min 30 s -- three
cold engine starts, each gated on the previous one's /health).
