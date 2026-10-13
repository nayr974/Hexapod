# Task 166: the decision engine's call comes off the brain's event loop (gx10-2)

Box: gx10-2 (the decision client is its module, 158). After 164, before 163:
a live latency cost on Ryan's turns outranks a labelling defect. Results:
`docs/results/166-the-decision-call-off-the-loop.md`. Found by gx10-1 while
preparing the 64 key write (2026-10-13 21:4xZ), ruled here. Author: the
planning session.

## The finding (gx10-1's reads, verified at the lines)

- `brain/src/brain/decision/client.py` is SYNCHRONOUS: `urllib.request`,
  `build_opener()` at `:152`, `self._opener.open(req, timeout=self.budget_s)`
  at `:193`, `DECISION_BUDGET_S = 0.250` at `:57`.
- Both consumers run ON THE EVENT LOOP: `social/moment.py:2198` is `decided
  = self.tick()` inside the async run loop, and `social/bid.py:430-437`
  calls `decider.verdict(...)` inside it. So each decision call stalls the
  loop that carries a turn in flight, the voice gateway and every HTTP
  route. D2 fires 4.0 s after each delivered act (`rows.py:631`,
  `OUTCOME_WINDOW_S`), D3 once per rung-4/5 act.
- The budget is PER SOCKET OPERATION, not total: urllib passes `timeout=`
  into the connection, so connect gets 250 ms and each read its own 250 ms;
  a half-open peer is unbounded by the budget. The docstring at `:14-15`
  ("THE BUDGET IS TOTAL") and `:151-152` (the opener keeps the connection;
  urllib sends `Connection: close` and reconnects per call) are both false.
- The degradation is invisible: `:195-206` `_note`s connect/timeout/http
  with no log line (a wrong key's 401 lands in `http` silently); the
  deciders' `describe()` dicts have NO CALLER (`MomentTask.describe()`,
  `moment.py:2691-2693`, omits them); nothing reads a `social.decision` row.

Ruled: the key is still written and the engine armed now (Ryan's 64), with
the cost stated in results 158: up to 250 ms of loop stall per decision call
in the worst case, p50 109 ms / p95 114 ms measured against the engine
(results 157), under his standing bound of one second on a turn's delay
(RYAN, 2026-09-19: voice wins, "a turn delayed under 1 s" is the bound).
gx10-1 lands the observability minimum and the docstring corrections in its
publishing commit (its steps 2 and 3); this brief is the structural fix.

## Steps

1. **Off the loop, with the budget TOTAL.** The decision call runs in a
   worker (a thread executor the client owns, or an async HTTP call with a
   single deadline); the 250 ms is one deadline across connect, send, the
   forward pass and the read, measured on the monotonic clock, and a call
   that misses it returns the fallback with `fallback_reason: timeout` and
   leaves no thread blocked on the loop's behalf (a worker still waiting is
   counted, not joined). The loop-side await never exceeds the budget plus
   scheduling slack; assert that in a test with a half-open fake peer (a
   socket that accepts and never answers), which under today's client is
   unbounded.
2. **The test shape task 131 names, not just the call moved.**
   `asyncio.to_thread` MASKS a missed-wakeup fault (the store writer's
   `to_thread` at `tools/memory.py:407`, task 131): the discriminating test is
   a plain `threading.Thread` producer with the loop otherwise idle, asserting
   the loop wakes within a bound, beside the `to_thread`-driven one. If the
   form chosen is an async client with no thread, say so and the test is the
   deadline test above plus a loop-blocking probe (a coroutine ticking at 10
   ms must not miss more than one tick across a 250 ms call against a slow
   fake peer).
3. **Loop stall measured, before and after, offline.** A bench arm on gx10-2
   against the real decision unit: a 10 ms ticker on the loop beside 200
   decision calls, max tick gap before (the synchronous client) and after;
   the before figure is the cost 158's results carry, the after figure the
   acceptance. No robot, no Ryan.
4. **Consumers unchanged in behaviour**: `Answerer.score` and
   `perform._words` get their verdict by the same interface (an await where
   the caller is async, or the fallback immediately if the caller must stay
   sync and the result arrives late, recorded as `fallback_reason:
   deferred`, a new vocabulary value added to the CHECK or enum where the
   writer declares them); the docstring at `social/decide.py:182-184` ("record is
   always the last thing") is corrected against `perform.py:165-179`, where
   a raise out of `l4.words` loses the row after the counters moved (gx10-1
   may have done this in its publish; rebase and keep one version).
5. **`docs/rules/turn-latency-invariants.md`** gains the finding (a
   synchronous HTTP client on the loop; the per-operation timeout masquerading
   as a total) in the same push as the results, that file's own rule.

## Acceptance

- The half-open-peer test bounds the loop-side wait; the 131-shape test and
  the ticker arm green, red on the pre-fix client; the before/after max tick
  gap in results 166 with the query and the unit's version.
- One four-gate receipt announced to gx10-1; the publishing restart is
  gx10-1's at its next publish, its step line reading the first
  `social.decision` rows and the loop ticker's gap if an instrument exists.
- Report once at done.
