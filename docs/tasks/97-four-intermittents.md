# Task 97: the four intermittent tests (gx10-1)

Box: **gx10-1**. Written 2026-09-24 by the planning session from gx10-1's
restart reports of 06:18Z and 08:12Z. After tasks 94, 93 and 96 A.

## Why

Four tests failed once each in the night's whole-tree runs and passed
alone and on re-run, none reproduced: perception's crop budget (the
known one), `tests/test_prefix_warm.py::test_the_deferred_warm_is_issued_once_when_the_last_chunk_is_out`,
`tests/test_shell_wsclient.py::test_the_link_talks_to_a_real_server_end_to_end`,
and `tests/contract/test_voice_protocol_v1.py::test_the_flush_hook_speaks_the_clause_the_cutter_is_holding`.
Three of the four are in the voice or body path. Four is a pattern, and a
receipt that needs a re-run to read green is a weaker receipt than the
protocol assumes. The one structural cause known (a `_run_queue` worker
that survived cancellation and leaked past close, task 91) was fixed at
08:12Z; whether it explains any of the four is the first question.

## Part A: reproduce before theorising

A.1. Each of the four run 30 times alone (the pass rate alone), then the
whole tree run five times with `-p randomly` or the order recorded, so
the failure is either reproduced with its order or bounded as under one
in N. A failure that never recurs after 91's fix is stated as
"unreproduced since 91", not as fixed.

A.2. For each failure that reproduces: the preceding tests in that order
(the leaked state suspects: an event loop still holding a task, a socket
left open, a module-level singleton, a clock patched and not restored),
found by bisecting the order, not by reading.

## Part B: the fix, per test

B.1. A fixture that isolates the leaked state (a fresh loop, a closed
socket asserted, the singleton reset) or a test that waits on the event
it means to observe instead of a sleep. Never a retry decorator, never a
wider timeout without the reason in the docstring (the 40 s drain budget
in 84 B is the precedent for a timeout resized with its reasoning).

B.2. The whole tree three times green in three different orders as the
receipt.

## Record

`docs/results/97-four-intermittents.md`; the isolation rule that emerges
into CLAUDE.md's test-harness bullet as a dated addition.
