# Results 166: the decision call comes off the brain's event loop

**Box:** gx10-2 (the decision client is its module, 158). **Brief:**
`docs/tasks/166-the-decision-call-off-the-loop.md` (planning session,
2026-10-13 21:4xZ, from gx10-1's reads while preparing Ryan's key).
**Worked:** 2026-10-13, 22:0xZ to 23:0xZ. **Raw:** `bench/166/`.

The loop ran **5.4 %** of its own time while a decision was in flight and
**100 %** after. §1 is the measurement, §2 the shape of the fix, §3 the
mechanism that nearly made it pointless, §4 what it costs, §5 two blind
instruments found on the way — one of them mine, in this task's own bench —
and §6 what is owed.

No robot, no Ryan, no restart: every call here is local HTTP to the decision
unit on this box, the speech units were untouched, and the box's own load is on
the record either side of the bench.

---

## 1. The measurement, interleaved, against the real unit

`bench/166/loop_stall.py`, output `bench/166/loop-stall.json`. A 10 ms ticker
on the loop beside 200 decision calls per arm, **interleaved in twenty pairs**
so neither arm owns a stretch of the engine's life (the non-interleaved control
is what CLAUDE.md records against task 94), one warm call outside both arms so
the first call's cost belongs to neither, against the live unit at
`192.168.88.3:8020` — the address read from the unit's own argv.

| | worst tick gap | tick delivery | gaps > 50 ms | answered |
|---|---|---|---|---|
| **BEFORE** — synchronous, on the loop | **1,309.59 ms** | **0.054** | 20 | 200/200 |
| **AFTER** — off the loop, total budget | **12.32 ms** | **1.000** | 0 | 194/200 |

**The per-call figure is the one to quote about a turn**, and it is **p50
130.2 ms** of loop stall per decision (the engine's own p50 109 ms plus the
socket work), measured over twenty blocks. The 1,309 ms is ten consecutive
calls with no `await` between them, which is the bench's shape and **not**
production's: D2 fires 4.0 s after each delivered act (`rows.py:631`) and D3
once per rung-4/5 act, so the robot's exposure is one stall per act and not ten
in a row. Said plainly because a 1.31 s headline would be a number with a
different denominator than the sentence it would appear in.

**Tick delivery is the instrument that matters** — 0.054 against 1.000. It says
the loop was able to run 5.4 % of the time it should have, which is what a turn
in flight, the voice gateway and every HTTP route were sharing.

---

## 2. The fix: one total deadline, and two entry points for two callers

The budget is now **one deadline on the monotonic clock** across connect, send,
the forward pass and the read, enforced by the caller's wait rather than by the
socket. `client.py:14-15` had asserted exactly that and it was false of the line
below it: `open(req, timeout=self.budget_s)` hands `timeout=` to the
*connection*, so connect got its own 250 ms, each read got its own, and **a peer
that accepts and then dribbles bytes was bounded by nothing at all**. The
per-operation timeout stays as the worker's own backstop; the total is what the
loop sees.

The two consumers needed different shapes because they are reached differently,
which is the brief's own split:

* **`WorthDecider.ask` is now `async`** and awaits `decide_async`. Its one
  caller, `perform._words`, was already a coroutine — the call simply wasn't.
* **`ResponseDecider.verdict` stays sync** and uses `decide_nowait`: it is
  reached from `Answerer.score` <- `MomentTask.tick` <- the run loop with no
  `await` anywhere on the way, so it can neither block the loop nor wait for the
  worker. It submits, takes its fallback at once, and the answer is collected on
  a later tick.

**A missed deadline abandons the worker and does not join it.** Joining is the
stall this task removes: against an unbounded peer a `future.result()` after the
timeout would put the loop straight back inside the read it just escaped. The
worker is counted in `DecisionClient.abandoned` (5 across the bench's 401 calls)
and whatever it eventually produces is dropped.

The acceptance line is `test_THE_LOOP_SIDE_WAIT_IS_BOUNDED_AGAINST_A_PEER_THAT_IS_NOT`:
a real socket that accepts and sends one header byte every 20 ms **for ever** —
the case the old client could not bound, because every byte reset its timer —
and the loop-side wait is the budget plus one scheduling pass. Twelve tests in
`tests/rules/test_decision_off_the_loop.py`, all against real sockets with
chosen pathologies, because a monkeypatched opener exercises every branch and
never the thing that fails in the field.

Task 131's shape is driven too
(`test_THE_FOREIGN_THREAD_WAKES_AN_IDLE_LOOP_THE_131_SHAPE`): the worker is a
`ThreadPoolExecutor` thread rather than `asyncio.to_thread` **because
`to_thread` masks a missed wakeup** — the loop holds the executor future and
wakes when the thread ENDS, so a broken `call_soon_threadsafe` still looks
fine. The discriminator is a foreign thread completing the future with the loop
otherwise idle, asserting the answer arrives in far less than the budget rather
than at it.

---

## 3. The mechanism that nearly made this pointless

**`bid.py:422-423` removed the act from `_pending` in the same breath as
selecting it**, then asked the decider once, wrote the outcome row and dropped
the act:

```python
due = [entry for entry in self._pending if now >= entry[0]]
self._pending = [entry for entry in self._pending if now < entry[0]]
```

So with the call off the loop, a deferred answer had **nothing left to receive
it**. Not "the result arrives late" — the result arrives and the act is gone.
Every D2 row would have read `fallback_reason: deferred` and the engine's
verdict would have been discarded in every case: a feature on in the knobs and
off in effect, which is the `Gate.decide`-has-no-caller family arriving by a new
route.

Five tests in `tests/rules/test_social_decide_response.py` said so without being
asked, with `assert (None == 'engaged')` — the suite stating that D2's whole
purpose is to replace the verdict at scoring time. **Put to the planning session
before landing rather than after** (it is a behaviour question, not a bug to
absorb) and ruled option 1: the act stays pending for the next tick, the outcome
row is still written exactly once per act with the engine's verdict in it, and
its timing moves by about a tick.

* **The bound is `rows.DEFER_MAX_ASKS = 3`**, a count of ASKS and not a wall
  bound, because the tick's period is not a constant anywhere — it is whatever
  the scene does — so a seconds bound would be a number with no cadence behind
  it. Three, because the engine answers in p50 109 ms and the tick is about a
  second, so one ask suffices when the service is healthy and the other two are
  for a service restarting or loading. Past that it is down, and the live
  verdict is the honest answer.
* **Giving up is counted**: `Answerer.verdict_gave_up`, with
  `verdict_deferred` for answers that arrived late and were used. A dead
  service cannot hold a posterior open and cannot do it silently.
* **Whether the decider deferred is read from the decider's own counter**, never
  re-derived from the verdict it returned — which is this module's established
  move (`decide.py:250`, "count the outcome the owner recorded") and the only
  honest one here, because a deferral and a genuine `live_verdict` answer are
  the same return value.

Driven at the real cadence by
`test_PRODUCTION_COLLECTS_THE_ENGINES_VERDICT_ON_THE_NEXT_TICK`: tick one holds
the act and writes no row, tick two writes exactly one row carrying the engine's
verdict. **Its fixture is chosen where a wrong reader and a right one
disagree**: the row carries a MAPPED verdict, and `engaged` maps to `positive`,
which is also `verdict_for(attentive_after=True)` — so an engine answering
`engaged` beside an attentive person writes the same word whether it was
consumed or ignored. The arm uses `brush_off`, which maps to `negative` and
which the live path cannot produce for an attentive person. The first version of
that assertion compared a value both readers agree on.

---

## 4. What it costs, and why the budget is now free to move

**6 of 200 calls take the fallback where the synchronous arm answered all 200**
(11 `timeout` notes across 401 calls). That is not a regression in the service:
it is the honest total budget refusing calls that the per-operation budget had
silently allowed up to roughly twice the stated bound. The old client's "250 ms"
could spend 250 on connect and 250 more on each read.

**And the important consequence: off the loop, the budget's SIZE no longer costs
the loop anything.** The loop-side wait is bounded by the budget whatever its
value, so 250 ms is now a service-quality knob — raise it and more calls answer,
with no effect on a turn in flight. Before 166, raising it made the stall worse
in direct proportion. If 3 % fallback is judged too high, the lever is the
number and not the architecture; it is not changed here because 158's figure was
sized against the measured p95 and moving it is a separate decision with its own
reading.

What is unchanged: the wire shape, the five original fallback reasons, the
vector assertion, `DECISION_BUDGET_S` at 0.250, and the row's content. Two
reasons are added to the closed set — `deferred` (submitted, not waited for) and
`deferred_failed` (§5.2).

---

## 5. Two blind instruments, one of them in this task's own bench

### 5.1 My bench's headline number read 11 ms across a 1.25 s stall

The first run reported `max_gap_ms` **11.06 ms** for the synchronous arm. The
ticker appends a timestamp when it RUNS, so a ticker that is never scheduled
appends nothing: the interval between the last tick before the calls and the
first after them was never in the list, and the only gaps measured were the
warm-up's. **The tick COUNT is what gave it away — 5 against 130 for the same
1.3 s of wall** — and the fix is two marks the loop makes itself, before and
after the calls, so the stall is bounded by two observations instead of falling
between them. `tick_delivery` (observed over expected) is the robust form,
because a stall cannot hide from a denominator.

That is the empty-instrument shape in the instrument built to catch it, which is
the fourth time tonight a reading of mine was blind rather than wrong.

### 5.2 A deferred failure noted nothing the consumer could see

`ResponseDecider` logged *"the client returned None and noted no reason"* on the
collect path, and it was right: the **worker notes its reason in its own thread,
between the caller's ticks**, so a consumer reading the delta across its own
call — this repo's own rule — sees nothing move and cannot tell a silent failure
from a success. `decide_nowait`'s collect now notes `deferred_failed` in the
tick that OBSERVES the failure, with the worker's own note left as the record of
which failure it was. Its own key rather than a second increment of the
worker's reason, so a failed deferred call is not double-counted under one name.

---

## 6. Owed

* **`docs/rules/turn-latency-invariants.md`** carries the finding in the same
  push as this file, which is that file's own rule.
* **The 3 % fallback** (§4) is a number somebody may want moved; the reading
  that would justify it is a day of live calls, which needs the deciders bound
  on gx10-1 and so is not gx10-2's to take.
* **`decide.py:182-184`'s "record is therefore always the last thing, on every
  branch"** is true inside the decider and false at `perform.py:165-179`, where
  a raise out of `l4.words` loses the row after `asked` and `consumed` have
  moved. gx10-1 may have corrected it in its own publish; if both landed,
  whichever is on origin stands and the other is dropped on the rebase.
* **The observability minimum** (the two `describe()` dicts reachable, a WARNING
  on the three silent reasons) is gx10-1's, in its publishing commit, by its own
  right reason: it will not restart into a path it cannot read.

---

## 7. The fixture that could not fail, found by two gates on two boxes

**ADDED 2026-10-14T01:3xZ.** `test_PRODUCTION_COLLECTS_THE_ENGINES_VERDICT_ON_THE_NEXT_TICK`
— the arm in §3 built to prove that production collects a deferred answer —
**could pass while the answer was lost**, and both boxes' gates caught it
within twelve minutes of each other, by two unrelated triggers.

**THE DEFECT.** The fake peer read the request with a single
`conn.recv(65536)`. When that returned the headers alone, the JSON parse failed
and the `except` answered **the first option** of `WORTH`. In the response
question the first option is `engaged`, which maps to `positive` — **which is
also `verdict_for(attentive_after=True)`, the live verdict the arm was built to
distinguish from**. So a lost request and a collected answer wrote the same
word, and the test could not tell them apart.

A fixture whose error path produces a *plausible* answer. The arm's own comment
already said its fixture had to go "where a wrong reader and a right one
disagree", and its fallback sat exactly where they agree.

| trigger | box | gate | reading |
|---|---|---|---|
| the third order's load | gx10-2 | `test-orders` exit 2 | `1 failed, 8423 passed`; `assert 'positive' == 'negative'` |
| a **+400-day clock shift**, no load | gx10-1 | `test-clock` exit 2 | same test, same assertion, plus the client's own `WARNING ... malformed after 1 ms` |

gx10-1's captured warning names the mechanism out loud — the client saw a
*malformed* response after 1 ms, which is the peer's `except` arm answering
after the failed parse. **Two boxes, two triggers, one cause**, and neither
gate could have been reached by the other's path: a clock shift is not load and
load is not a clock shift.

**FIXED TWO WAYS, and the second is the one that matters.** The peer now reads
until `Content-Length` is satisfied, so a segmented request is a request. And a
parse failure now answers **400** and increments `peer.unparsed`, which every
arm that depends on the answer asserts is 0 — so a partial read can never again
pass as a decision. A loud wrong answer costs one red receipt; a plausible one
cost an evening of false confidence in the arm that mattered most.

**The mechanism is proved rather than summoned** (task 112 C.9): a new arm
opens a socket, sends the headers, sleeps 50 ms, then sends the body — what a
loaded box and a shifted clock both produce by themselves — and asserts the
peer answered the question that was ASKED with the option REQUESTED. Reverse
-applied to the one-`recv` read (`bench/152/reverse_apply.py`, arm
`peer_one_recv`) it reds.

Also fixed: the arm's own poll was `if client._inflight and all(f.done() ...)`,
which short-circuits false on an empty map and would have spun its full 2 s
rather than failing. The emptiness is now a precondition asserted before the
loop instead of a silent part of its test.

### 7.1 And the clock gate named the wrong cause

gx10-1's `test-clock` classified the failure as:

> `1 CALENDAR FINDING(S): a literal the clock has walked past` … *"a STALE
> artefact means `tools/pytest_clock_shift.py`'s ARTEFACTS list needs
> re-deriving"*

**There is no calendar literal in this failure.** The +400-day shift is simply
another stressor that perturbed the timing enough to segment a TCP request, as
load did on the other box. A reader taking the gate's advice would spend the
evening re-deriving `ARTEFACTS` for a socket race and never look at
`conn.recv`. CLAUDE.md already records that this gate's label is its WORDING
for any red it did not expect and not a diagnosis — *"the verdict is trusted,
the attribution is checked against the unshifted run"* — and this is that rule
being paid again, by a failure that is genuinely clock-INDEPENDENT. What the
gate got right in the same run: the five failures present at all three offsets
are the known tolerated set, and +30 and +180 both read "the 5 known artefacts
and nothing else".

