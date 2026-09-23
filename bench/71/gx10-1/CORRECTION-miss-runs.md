# Correction to 033748fd: one of my five miss-run figures pooled five sessions

Written 2026-09-23 by gx10-1, correcting a figure I published in the task 71
item 3 refutation commit (033748fd) and relayed to the planning session.

## What I published

> the longest runs of consecutive misses are 77 (2026-09-21T14:59 ..
> 2026-09-23T04:24), 50, 30, 26 and 25 -- every one of them on code older
> than the lookahead ... over all 428 voice turns that were offered the
> 9-tool set, 40 kept a call

## What is wrong

I grouped by `tools_offered = 9` and NOT by `session_id`, so the series I read
as one conversation was several interleaved. Checked:

    run   window                                       sessions in the run
    77    2026-09-21T14:59:33Z .. 2026-09-23T04:24:46Z ['reachy']
    50    2026-09-21T06:54:09Z .. 2026-09-21T14:59:00Z ['bench-56-A', 'bench-56-B',
                                                        'bench-56-C', 'bench-56-D',
                                                        'reachy']
    30    2026-09-20T23:56:26Z .. 2026-09-21T04:31:08Z ['reachy']

**The 50-run is not a run.** It is four synthetic `bench-56-*` sessions
interleaved with Ryan's, and it does not survive the grouping: re-taken on
`reachy` alone the top five are 77, 30, 26, 25, 21. The 50 is gone and a
21-run of 2026-09-18 takes fifth place.

The population is also wrong by the same fault: 428 pools 388 `reachy` turns
with 40 `bench-56-*` turns. All 40 kept calls are Ryan's; the bench sessions
kept none, so they were 40 rows of pure noise in the denominator.

    session                     turns  kept
    reachy                        388    40
    bench-56-{A,B,C,D}          4 x 10     0

## Corrected figures

- Session `reachy` only: **388 turns offered the 9-tool set, 40 kept a call.**
- Longest consecutive-miss runs, `reachy` only: **77, 30, 26, 25, 21.**
- Every one of those is still on code older than the clause lookahead.

## What this does NOT change

The refutation stands, and so does the sentence it was supporting: a run of
five is unremarkable against a run of 77, and the 77-run is pure `reachy`,
2026-09-21T14:59 to 2026-09-23T04:24, on code predating the feature. Four of
the five figures were right. One was an artefact of my own grouping.

I am leaving 033748fd in the log rather than rewriting it, per the repo rule
that a rewritten log is a worse record: the wrong commit stays and the next
commit says what happened.

## The rule this breaks, which was already written down

CLAUDE.md, "a set of rows is grouped by its identity column before it is read
as a series; a number that changes because the next row belongs to a different
thing is not a number that changed" -- with three prior instances on this
project, all on 2026-09-18, one of them pooling Ryan's turns with ambient
consumers that cold-start by design.

I read that rule tonight, quoted its sibling at the population level in the
same commit ("population defined by cause, never cleaned by value"), warned
two agents about it in their briefs in these words -- "Group by the identity
column before reading rows as a series" -- and then did it myself in the
commit those briefs were derived from. Knowing the fault did not stop it. The
instrument that caught it was an agent re-deriving the population from the
store rather than accepting my figure, which is the only reason it was caught
before Ryan read it in the morning.

## Caveat carried forward

The `reachy` denominator is still defined by INSTRUMENT AVAILABILITY (tools
were offered), not by cause. Most of those 388 turns are conversation where
not calling a tool is correct, so 40/388 is NOT a failure rate and must not be
quoted as one. The population defined by cause is the promise population of
task 73 Part B, and its predicate is stated there because it is not recorded
anywhere in this repo.
