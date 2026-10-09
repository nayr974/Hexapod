# Task 149: the gaze feed survives a restart, and says which silence it is in

**Box: gx10-1's.** **Written:** 2026-10-09 by the gx10-1 session, under the planning
session's ruling of 2026-10-09 ~16:1xZ, from the finding at `cd84d01b`
(`docs/results/gaze-feed-runtime-directory-fault.md`).
**Results:** `docs/results/149-the-gaze-feed-survives-a-restart.md`.

**ONE CORRECTION TO THE RULING, STATED FIRST BECAUSE THE BRIEF RESTS ON IT.** The
ruling says this fault "explains his 'not tracking my face' after today's restarts".
**It does not, and the timeline refutes it.** Ryan complained at **15:3xZ**; the
`RuntimeDirectory` deletion happened at **15:37:50Z**, *after* his message, and it
self-heals on the next detected face. What actually explains his complaint is a
different fault, measured and now mitigated (see §0.1). This brief is still worth
building — the deletion is real, and it makes every future restart a silent
tracking outage — but it is **not** the cause of what he reported, and a results file
claiming it was would be wrong.

## 0.1 WHAT DID EXPLAIN IT, for the record and because it changes this brief's priority

The brain's gaze policy was `Follow(who="id:Ryan")` and **every frame perception
writes carries `who = None`**, so `gaze_policy.py:628`'s
`passes = policy.who is None or who == policy.who` was False for every frame.
Measured live with him in the room, identity resolved: `passed` frozen at **22**
while `dropped` climbed to **8,429**, `delivered` frozen at **3,805**, and the
relay's `cursor` tracking the document's `seq` in lockstep the whole time — so the
feed was healthy and the policy was discarding all of it.

`frame_who()` (`gaze_policy.py:322-330`) reads `frame["label"]`, falls back to
`track:<id>`, else `None`; **`perception/src/perception/gaze.py` sets none of the
three.** And the policy was named on every presence: `social.gaze_policy` rows show
`follow`/`id:Ryan` at 15:04:30, 15:05:55, 15:07:00, 15:24:23 and 15:24:50 —
**0 unnamed follow rows since 2026-10-08T08:04**, and the first named follow is
**2026-10-05T22:52:10**, so the fault predates both knobs' current settings.

**Mitigated at 16:13:15Z** by returning `BRAIN_GAZE_POLICY` and
`BRAIN_SOCIAL_MOMENT` to `0`, which gives `Follow(None)` — the code's own
"today's behaviour, every face passed" (`gaze_policy.py:292-298`). Verified with a
face in frame: **`passed` 11 → 197 climbing ~8.5/s, `dropped` 0, `synthetic` 0,
`delivered` equal to `passed` at every sample, 0 clamps, head yaw spanning 39.2°.**
The named-`Follow` repair is a separate piece of work already in flight.

**Consequence for this brief:** item 3's "name which silence it is in" is the half
that would have caught §0.1 too, because `policy: follow` with `passed` frozen and
`dropped` climbing is what "working" looked like from outside. **Weight item 3
accordingly.**

## The fault this brief fixes

`deploy/brain.service:234` declares `RuntimeDirectory=hexapod` and says nothing about
`RuntimeDirectoryPreserve`, which takes systemd's default of `no` (confirmed on
the running unit by `systemctl --user show`; **the string does not appear in the
unit file at all** — corrected 2026-10-09, it was written as "declares"), so **the brain's
stop deletes `/run/user/1000/hexapod` and everything in it.** `faces.json` and
`frame.jpg` return within one tick because their writers are periodic.
**`gaze.json` does not**, because `perception/src/perception/gaze.py`'s `GazeStage`
writes only on a `send()`: `select()` returns `None` with no detected track, and
`release()` (`:825`) returns immediately when `_locked is None` — its own docstring
says the release happens *"ONCE, on the edge"*, explicitly not a heartbeat.

**So every brain restart silently kills face tracking until the next person walks
into frame.** Measured: a gated restart at 15:37:50Z, and twelve minutes later
`faces.json` (75 B) and `frame.jpg` (58 KB) were current to the second while
`gaze.json` was still absent, with perception logging **0 ERROR and 0 WARNING**.

And the relay's `absent` is **ambiguous across four conditions needing different
responses**: no face in frame (correct, harmless), perception dead, the path wrong,
and the brain's own restart just deleted it. It logs only on the present→absent
**transition**, so twelve minutes of silence produces no line at any level.

## The items

### Item 1 — `gaze.json` moves to a perception-owned path

Out of the brain's `RuntimeDirectory`, exactly as `sev.default_pause_path` was moved
in task 111 D.7. **Both sides must move in one step**: perception's
`PERCEPTION_GAZE_PATH` and the brain's own resolution
(`gaze_relay.py:463`, `default_gaze_path()`). A mismatch is the same outage wearing a
new cause, and it would be silent for the same reason — so **the test asserts the
producer's resolved path and the consumer's resolved path are EQUAL**, not that each
is correct in isolation.

### Item 2 — the writer heartbeats

A periodic rewrite of the current state **including "no track"**, so that an absent
file means **dead, or wrong path, and nothing else**. Keep the relay's cursor
semantics intact: rewrite the envelope with an **unchanged `seq`** and a moving `ts`
when there is no new target, so nothing new is pushed. Pick the period from the
relay's `poll_hz` (30.0) and the 400 ms `DEFAULT_TARGET_TTL_MS` rather than typing a
number, and say which one you derived it from.

**A trap to respect:** the horizon at `gaze_relay.py:822` is
`min(target_ttl_ms(frames) or DEFAULT_TARGET_TTL_MS, MAX_HORIZON_MS)`, and
`target_ttl_ms` (`:614-629`) returns **the newest TARGET frame's own `ttl_ms`,
deliberately skipping HOLDs**. So the horizon is a property of a **frame** while
`age_ms` is a property of the **document**. A heartbeat that carries no target frame
will be judged against `DEFAULT_TARGET_TTL_MS`; a heartbeat that carries a stale
target frame will be judged against that frame's TTL. **Decide which, deliberately,
and pin it** — this is the same edge-driven-read-as-continuous shape as the fault
itself.

### Item 3 — the relay names which silence it is in

On `/health`, and a **row on each transition**, per the fail-open-below-ERROR rule: a
degradation whose only symptom is an absence is the one thing a log-level count
cannot find. The four conditions above must be distinguishable **by name**, and
"no face in frame" must read as the harmless case it is rather than as a refusal.

**This item also owes the counter pair as a readable instrument**, because §0.1 shows
the policy name alone is actively misleading: publish `passed` against `dropped` over
a window where a reader can see both, and make a step line able to say "the knob is
on AND frames are reaching the body", which nothing can say today.

### Item 4 — the test reproduces the defect on the pre-fix code

A **restart-shaped deletion with no face in frame**, asserting the relay ends up
stuck in synthetic `explore` with `gaze.json` absent indefinitely — and that it does
**not** after the fix. Reverse-apply red, verbatim, in the results.

## Landing it

**One gated restart, together with the ForceBus re-weighting from Ryan's head-motion
stop**, whose step line reads **the first `gaze.json` written after the boot** — which
is the item-2 heartbeat proving itself, since before this change there would be no
such file until someone walked in.

Rebase onto gx10-2's four commits (`a5408a6e..a946a6a2`), already on origin.

## Out of scope

The named-`Follow` / `who` repair of §0.1 (separate work, in flight), the
`AttentionVoice.EMOTION_SUPPRESSION` weighting (Ryan's stop, in flight), and
perception's ~15% tick overruns with the `pose` stage at p95 82.8 ms — pre-existing,
present even while tracking worked at 8 targets/s, and not this brief's.
