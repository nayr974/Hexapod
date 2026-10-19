# Results 238: the briefing uses the newest digest, whatever its age

Box: **gx10-2** (build); **gx10-1** publishes at its next gated brain restart.
Worker: the gx10-2 session, 2026-10-19 19:2xZ. Brief:
`docs/tasks/238-the-briefing-uses-the-newest-digest-whatever-its-age.md`.
Serves `docs/architecture/personality.md` **sections 9 and 7.1**.

**Audit row annotated:** section 9's briefing row, with 238 IS IN THE TREE,
NOT YET LIVE.

**His ruling is the whole specification.** RYAN-DECISIONS 96, verbatim: *"the
last successful is fine, no matter how old. I might go on vacation for a week,
that doesn't mean what's there is wrong."*

---

## 1. The fault, and why the guard it runs into is correct

`interest_frame` read the night's digest through
`Digest.of(store, None, target_date)`. `of`'s date guard (`digest.py:243`,
verified in the hour) returns an EMPTY digest unless the stored
`mind.becoming` row's `date` equals the day asked for.

**That guard is right, for its callers.** Seven nightly legs call `of` —
`curiosity`, `episodic`, `becoming`, `people`, `intentions` (twice) and
`rituals` — each integrating ONE target date, and s4.4's re-run guard turns on
exactly that comparison: a row for another day is not this day's digest.

**It is wrong for a reader asking what the robot knows of him.** The frame is
the only caller passing `ctx=None`, which is what distinguishes it, and on any
morning whose nightly failed its richest surface vanished in silence and the
block filled from the people record alone. Measured over 2026-10-17 to 19 in
results 223 section 7.

232 has since made that failure retryable, but his ruling does not depend on
the retry: a nightly that fails is always possible, and a week away is his own
example of a digest that is still right.

---

## 2. Step 0: the premises

`digest.py:243` reproduces exactly as the brief cites it. The caller census
below was taken by grep over `mind/` and `brain/` and splits cleanly: **seven
legs pass a digest ctx and a target date and must keep the guard; one caller
(`briefing.py:460`) passes `None` and is the frame's.** Nothing failed to
reproduce.

---

## 3. What was built

`Digest.newest(store)` — a **separate entry point beside `of`, not a loosened
guard**, because both questions are live and the legs still need theirs. It
returns the stored digest whatever its date, or None when no row was ever
written.

**No age limit, deliberately.** "No matter how old" is the ruling, so a bound
at any age — however reasonable-looking — would be a decision he already made
differently. Pinned at 1, 7, 30 and 365 days.

**A row with no readable date is ABSENT, not dated to today.** The frame's job
here is to say how old the day is; a row that cannot be placed in time cannot
do that, and defaulting it to today is the invention the whole surface exists
to avoid.

**The digest's own date travels with every line it produced**: `"last night"`
when the digest IS for the frame's day, else `"on <date>"`. A seven-day-old
theme rendered as "last night" is the stale-row fault 230 fixed in the room
block three tasks ago — a true statement about an earlier instant, served as a
statement about now. The common case keeps its plain words; the date is
carried because the digest might be old, not so every line reads like a
citation.

---

## 4. Tests

`tests/rules/test_briefing_newest_digest.py`, **13 arms, all passing**. Every
fixture is built by calling `Digest.to_state`, the shape the nightly writes.

The arm that matters most is the one asserting nothing moved:
`test_THE_NIGHTLY_LEGS_DATE_EXACT_READ_IS_UNCHANGED` drives `Digest.of` on the
same seven-day-old row and requires an EMPTY digest back. Loosening the guard
would have passed every other arm in the file.

223's privacy line is re-asserted here rather than assumed, because 238 changes
what reaches the frame: the block may carry his subjects into a local prompt,
the row may not.

**Reverse-apply**: `test_THE_PRE_238_FRAME_LOSES_THE_WEEK_OLD_DIGEST` drives
`Digest.of(store, None, target_date)` — exactly what `interest_frame` called
before this task — and asserts it returns the empty digest on the row the fixed
frame renders. The live defect, not a mutant of it.

**And the frame's read was mutated back**: with `Digest.newest` replaced by the
pre-238 `Digest.of` call, **8 of 13 arms go red**; the five survivors are the
ones asserting absence, today's digest, and the legs' unchanged guard.
Restored and asserted byte-identical by sha256.

---

## 5. Owed

* **The publish — gx10-1's**, at its next gated brain restart. The first
  briefing after it is the live read: whether the frame's `digest` surface is
  present, and the date it carries.
* **Section 9's prose line** is the planning session's; the audit row is
  annotated here.
* One thing this does NOT change: `mind.becoming` is a single keyed row, so
  "newest" is simply what is there rather than a scan over history. Pinned,
  because a reader could reasonably expect otherwise.

---

## 6. The publish on gx10-1 (gx10-1's section; the code is gx10-2's)

*Measured here*, 2026-10-19. The last gated restart of the session, ruled by the
planning session to take **whatever had landed rather than wait for what had
not**.

**SPAN** `f167c8af` (tree `8f480317`'s predecessor) → **`7d603663`**, tree
**`8f480317`**: 5 commits, **3 code paths**, read from `git diff --name-only` and
not from a sentence — `mind/src/mind/digest.py`, `mind/src/mind/briefing.py`,
`tests/rules/test_briefing_newest_digest.py`. **Passenger: 238 alone**; the other
commits are records. Every code commit in the span was receipted by its author
(gx10-2's **gates238b**, `sum-of-exits 0 over 2 gates`, 9,660 passed / 14
skipped), and nothing of gx10-1's was unreceipted — its 235 rider had already
gone live at 19:44:51Z and its last push was docs-only.

**THE GATE AND THE ORDER.** Quiet gate **OPEN on five clauses**, re-read in the
same call as the restart and chained on `$?` in a variable. Clause 5 printed his
quiet as **2,645.1 s** (his last turn 20:18:52.015Z) and did not wait on it.
`restart_ordered.py` exit 0 at 21:03:15Z — brain, then **the store socket
ANSWERED after 1.132 s on probe 2**, then perception. Live tree advanced by
fast-forward to the pushed commit; all four `.pth` shas unchanged
(`ecf7a632`, `74a52cf0`, `30109e33`, `52d413a5`); `porcelain 0` either side.

**THE DONE LINE, from the new children's own rows.** Brain wrapper 2364219 →
**child 2364222**, holding **3 fds** on `hexapod.db`; `brain_started` at
21:03:12.643Z carrying **`commit=7d603663`**, matching the tree the units run
from; perception's new child **`tick_started` at 21:03:18.384Z (+3.1 s)**. Knobs
on the new child: `BRAIN_SOCIAL_MOMENT/ANSWER/SCENE/SPEECH/INTERPRET=1`,
`BRAIN_GAZE_POLICY=0`, `BRAIN_REST_CIRCADIAN=1`, `BRAIN_PRESENCE_CONFIRM=1`.

**226 SURVIVED THE RESTART**, checked rather than assumed: the aside counters are
present on the new process (`asides 0`, `asides_no_band` **136**, the rest 0) and
`passed`/`dropped` reset, which is what a new process looks like. The 136 in a
15-second-old process is **the same boot-`Follow(None)`-at-`f=0.0` accrual that
section 4.2.1 of results 226 diagnoses, reproducing on demand** — the band
correctly returning None with nobody in frame.

**The first minute reads W=16 / E=3**, against the 19:44Z boot's **40 / 165**.
Both are the Roon client's reconnect noise (results 226 §4.2.2, task 222's
subject), so that noise is **intermittent rather than per-boot** — which is worth
recording, because a step line that read 3 ERRORs as healthy and 40 as a
regression would be reading the same cause twice.

**238's step 5 is NOT readable tonight** and is owed: it is the **2026-10-20
08:45Z** nightly, the first after this publish. Whether `RETRY_MAX_DAYS = 3`'s
edge is inclusive has **not** been read, so 2026-10-17 clearing is not assumed.
