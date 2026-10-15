# Task 185: recall's exclusion fails closed, and the utterance filter is seen to keep

Box gx10-1. Brief `docs/tasks/185-recall-fails-closed-and-the-filter-is-seen-to-keep.md`
(the planning session, 2026-10-15). Serves `docs/architecture/personality.md`
sections 7.2 and 8. Receipt `gates185` green at 2026-10-15T03:29:41Z on tree
`94bc4d80`, published by a gated restart at **03:40:56Z**.

## 1. Recall fails closed on a missing session

**The fault.** `recall.py:319` was `if session_id is not None: hits =
_scope_to_session(...)`. A caller that omitted the argument got the UNSCOPED
corpus-wide pool, so the inner life's hidden session would surface inside his
conversation through one careless caller — the `_flag` denylist shape inside a
privacy rule, and the old docstring said so out loud ("`None` leaves the store
corpus-wide").

**The caller enumeration, by following the calls.** `recall()` has two entry
points into the scoping line, `recall()` and `recall_for_turn()`, which
forwards `**kwargs` (`recall.py:381`). Following every import of the module
across `brain/src`, `mind/src`, `perception/src`, `body/src` and `tools/`:

| call site | enclosing | passes |
|---|---|---|
| `brain/turn/engine.py:4642` (arg at `:4654`) | `RunEngine._prepare_recall` | **`run.session_id`**, always — `Run.session_id: str` is required and non-defaulted (`turn/turns.py:179`) |
| `brain/app.py:2361` | `Brain._build` | injects the hook; the arg is the row above's |
| `recall.py:381` | `recall_for_turn` | passthrough — **None if absent** |

That is the whole production set. `mind/src` reaches recall not at all (it
imports nothing by contract). `BRAIN_RECALL` is ABSENT from `brain.env`
(presence only, counted; no value read), so `app.py:1477`'s default `True` is
in force and recall is live on every turn.

**The one caller that legitimately wanted cross-session recall is reported, not
accommodated.** `bench/11/partC/recall_timing.py:132` measures recall latency
over a copy of the live store, deliberately corpus-wide. It now returns
`reason='unscoped'`, 0 hits, with the WARNING. **No `allow_corpus_wide=True`
was added**: an escape hatch for a benchmark is how a privacy default becomes
optional. `bench/` is a record directory and was not edited; the break is
recorded here as a known consequence for whoever next runs it.

**The mechanism: return nothing, not raise** (`recall.py:306-307`, reasoned in
a comment at `:290-305`). A raise would escape into exactly one
`except Exception` that happens to sit at `engine.py:4650`, while three
docstrings promise this module never raises — a privacy fix that can kill a
turn is a fix that gets reverted. Returning nothing is unconditionally
fail-closed: zero hits cannot leak. The refusal is the **first statement of the
function**, before the deadline, the `min_chars` short-circuit and every leg,
so no corpus-wide read is issued at all.

The cost is silence, and the silence is paid for twice: `UNSCOPED_REASON =
"unscoped"` (`recall.py:99`) is **deliberately distinct from `"empty"`** — the
fault being replaced was a silence nobody could tell apart, and a test asserts
`reason != "empty"` — and a ledger row records it.

**The counter row**, `source='gateway'`, `$.event='recall.unscoped_refused'`,
keys `{event, reason, caller}` asserted EQUAL to the real row rather than by
membership. `gateway` is the source `RunEngine._record_recall` already writes
recall's own cost row under, so "recall ran" and "recall refused" are one
`ledger_source_event_id` scan. **One row per refused call, carrying the caller**
(`module:lineno`, `recall.py:552`): "someone called recall unscoped" is not
actionable, "this line did" is. The write is itself wrapped — the refusal
stands whether or not it counts.

### 1.1 Declared BRAIN-ONLY, against this task's own brief

The brief asked for both `row_keys` modules. `row_keys.py`'s
`TOOL_LOOP_REFUSED_READ_ONLY` note (results 177) says the opposite for a row
only the brain writes: `MIRRORED` is built from `vars(pk)`, so mirroring
applies to names perception HAS, and declaring one its writers never write is
the invented-spelling fault from the declaration side. **The precedent wins
over the brief.** The agent that built this followed the brief and flagged the
conflict rather than silently choosing, which is why it was caught.

**And checking it caught the same fault in 182.** Perception has **zero**
briefing writers — the only file under `perception/src` that mentions the
briefing is `row_keys.py` itself — so the twelve `BRIEFING_*` names mirrored
there by 182's brief were twelve declarations nothing writes. Both families are
out: 15 names and their `__all__` entries, perception 1,819 → 1,783 lines. The
cause was one generic instruction ("both copies in one commit") carried from a
brief where it was right into two where it was not.

The round-trip test now **pins the decision instead of losing it**: it asserts
the three names are declared brain-side AND absent from perception, so a later
mirror fails and the reader is sent to the note.

### 1.2 The reverse-apply

Same script against both versions, over a synthesised 4-row two-session store
(`reachy` ×2, `reachy-iv` ×2; text invented, nothing copied from the live
store).

    BEFORE (recall.py at cc7cb8e9):
      session_id='reachy'      turns_hits=2  sessions=['reachy']
      session_id='reachy-iv'   turns_hits=1  sessions=['reachy-iv']
      session_id=None          turns_hits=3  sessions=['reachy','reachy-iv']
      ledger gateway rows written: 0

    AFTER:
      session_id=None          legs=[]  turns_hits=0  sessions=[]  reason='unscoped'
      ledger gateway rows written: 1

The two scoped rows are the denominator: the population could have been
non-zero and was. **The None call really did return both sessions' rows.**

### 1.3 Twenty existing tests depended on the unscoped default

All 20 passed no `session_id` and went red; each is now scoped. Three were not
mechanical:

- `tests/rules/test_recall.py:250` — the control **was the defect**
  ("corpus-wide, the other session's line is the best hit"). Now scoped to the
  row's own session, proving the same reachability without asking for the leak.
- `tests/rules/test_recall.py:523` — the same shape.
- **`tests/golden/test_compaction.py:135` would have passed VACUOUSLY.** It
  asserts `assistant_hits == []`, and a refusal returns an empty hit set — so
  after this change it would have been green for the wrong reason. It now reads
  the session off the row the turn just wrote, with its existing
  `"camera came back"` assertion as the denominator.

## 2. The filter is seen to KEEP, not only to drop

`residents.py:187` had been measured dropping 0 of 3 and had **never been seen
to keep**. Eight states are now driven — the seven values of `turns.source`'s
live CHECK plus NULL — with the kept set asserted as a **set equality**, not
membership: a membership check passes while extra rows leak.

`overheard` is **dropped, and the design is not silent about it**:
`docs/rules/mind-inner-voice.md:75` — *"tail … `turns` (role user, via
voice/web)"* — and `:148`/`:424` carry OVERHEARD as its own brief block fed
from `overheard.jsonl`. It is another human; mining it here would file somebody
else's sentence as a thing Ryan said.

Tests at `tests/rules/test_mind_loop.py`: `:557` parses the CHECK **off the
running schema** via `sqlite_master`, so an eighth value added by a future
migration is driven through the filter and fails an equality that names itself;
`:577` the eight-state keep/drop; `:613` overheard, with a `voice` control
through the same call so the drop is not an empty read; `:629` the cursor
advances past a rejected row; `:641` one spelling.

**Reverse-apply** (the filter line deleted): all four go red and the keep-set
test names exactly what leaked — the `iv_proposal`, `iv_proposal_deliver`,
NULL, overheard, presence and social rows, six extras against the two expected.

### 2.1 A THIRD copy of the pair, invisible to the existing pin

`residents.py:187` held a literal `("voice", "web")` beside
`row_keys.HIS_TURN_SOURCES` (`row_keys.py:2337`) and
`tools/quiet_gate.py:RYAN_SOURCES`. `test_inner_life.py:237` pins only the
first two to each other — **two literals cannot see a third copy**, so drift
here was invisible. The filter is now `if row.get("source") not in
HIS_TURN_SOURCES:` (`residents.py:197`), with a test asserting it via
`ast.unparse`, which strips comments so the explanatory comment quoting the old
literal is not what passes it.

### 2.2 The live read, and the window that would have lied

Query (the `IN` list built from `HIS_TURN_SOURCES`, not retyped):

    SELECT COALESCE(source,'<NULL>') src, COUNT(*) m,
           SUM(CASE WHEN source IN (?,?) THEN 1 ELSE 0 END) kept
    FROM turns WHERE role=? AND ts >= ? AND ts < ? GROUP BY src
    PLAN: SEARCH turns USING INDEX turns_ts (ts>? AND ts<?)

**The measurement window, 2026-10-13 to 2026-10-15 (48 h)** — chosen because
both kept sources AND three dropped ones are present, so neither half is
measured against an empty population:

| source | M | kept |
|---|---|---|
| voice | 149 | **149** |
| social | 71 | 0 |
| `<NULL>` | 12 | 0 |
| presence | 2 | 0 |
| web | 1 | **1** |
| **total** | **235** | **150** |

**And the obvious window would have lied.** Over `RETAIN_S`'s hour
(`residents.py:69`, 3,600 s — all `state.mind.utterances` holds), the same
query reads **kept 0 of 1**: one `social` row and nothing of his. A live read
taken there would have measured a zero from a working filter, indistinguishable
from a broken one. All-time, for `overheard`'s only denominator: kept **3,999
of 4,584**, with overheard 0 of 16.

## 3. The publish, and the step line

`job_grid --window-minutes 2` CLEAR (rc 0, run bare) for the restart window;
the next model fire was 11:00Z `boundary_0400`. Quiet gate OPEN on five clauses
(rc 0, bare). Restart **03:40:56Z**, child 313620, `NRestarts 0`, `/health` 200
within 3 s, four `.pth` sha256 identical either side, and the four changed
blobs identical between origin and the receipted tree `94bc4d80`
(`recall.py 7e840395`, `residents.py 3f42c26c`, `brain/row_keys.py 7fa4a248`,
`perception/row_keys.py c7dc1f0f`).

### 3.1 CORRECTED: WHICH PASSENGER THE RESTART ACTUALLY CARRIED

This section first said *"`mind` is live on this box for the first time in this
restart, carrying 183's `REFLECTIVE_SOURCES` owner"*. **That was wrong twice,
and the planning session caught it by reading the tree.**

- **183 is not on origin.** `mind/src/mind/common.py` exists and contains
  `REFLECTIVE_SOURCES` **zero times**; gx10-2's 183 commits were held for a
  re-receipt. I took its forward-looking sentence — *"whichever publish you
  take next carries it"* — written while 183 was in flight, and recorded it as
  a fact about a restart that happened before 183 landed. **A relayed claim
  about a future state, written down as a measurement of a past event.**
- **I computed the wrong span.** A restart carries everything since the LAST
  RESTART, not since the last push. `3a250f89..236f2613` — my push's own span —
  holds **0** `mind/` paths. The true span is the previous restart's tree to
  this one, `19641c4d..236f2613`: 25 commits, 19 code paths, and **2** under
  `mind/`.

**What really went live under `mind/` is 181's addition, in commit `8adced2e`,
not 183's consolidation:** both `REFLECTIVE_SOURCES` literals
(`mind/residents.py:108`, `mind/mood.py:108`) grew the inner life's four tags,
and `INNER_LIFE_SOURCES` was declared at `mind/residents.py:99` — in `mind/`
rather than beside its writer because `mind/` cannot import `brain/`. The
duplicate literal is still a duplicate, held equal by a test, with one owner
named as the follow-up 183 is building.

**"For the first time" was wrong too:** `mind/` is imported by the brain unit
and has been live at every restart; what was new here is those two files'
contents.

**And the shape of the error is the exact inverse of the rule I cited for
it.** I wrote that an unnamed passenger is how a change gets credited to the
wrong landing — then named a passenger that was not on the train, which
credits a landing with a change it does not contain. Naming the passenger only
helps if the name is read off the tree. The honest form is a diff between the
previous restart's tree and this one, which is what §3.1 now carries.

**The counter's presence after:**

    PLAN: SEARCH ledger USING COVERING INDEX ledger_source_event_id (source=? AND <expr>=?)
    recall.unscoped_refused rows: 0          -> ABSENT
    declared key set: {event, reason, caller}
    recall rows all-time: 4,421, newest 2026-10-15T03:03:01Z

**Zero is the expected reading and it is not evidence the fix works.** The
caller enumeration is closed and every production caller passes a session, so
this counter should read 0 for ever; it is a **tripwire**, not a measurement.
Its value is that a non-zero reading means a caller was added that forgot the
session, and it carries that caller's `module:lineno`. The zero is meaningful
only because §1's enumeration is closed — on its own it would be the
`0-of-41-whose-precondition-never-recurred` shape.

**One honest limit: the new recall path is LIVE but UNEXERCISED.** Recall runs
on his turns, and there have been **0 recall rows since the restart** because
he is not present. The scoped path is proved by the reverse-apply and by 42
tests, not by a live hit. The utterance resident, by contrast, is ticking:
`state.mind.utterances` `cursor=8910`, `updated_at=2026-10-15T03:41:07.925Z`,
11 s after the restart.

## 4. A fault of mine in the launch

The pre-flight census I hand-rolled matched `*-m pytest*` against whole command
lines and matched **its own shell, three times** — the pattern appeared in the
`bash -c` snapshot running it. The guard computed its verdict from the count
rather than printing a typed constant, so it refused and nothing launched on a
false positive. But `tools/box_census.sh` already exists, is tracked and
tested, and matches on **argv positions, never on the whole command line** —
its header records the `-m pytest` blind spot it was written to close. Driven
on the same box it returned zero matches. I wrote a worse copy of a tracked
tool rather than calling it, which is the retype rule the repo has in writing.
