# 309: why the robot keeps raising the same topic

Serves `docs/architecture/personality.md` sections 3 (the social mind) and 4
(the inner life). Box gx10-1, a READ: nothing spoken, played, unmuted,
restarted or edited under `brain/` or `mind/`. Window 2026-10-27T23:51Z to
2026-10-29T23:51Z, bound read from this box's clock (`date -u` =
2026-10-29T23:51:01Z) in the same call as the census. Every figure below comes
from a command in `bench/309/queries.sh`, lettered C1 to C12; raw rows in
`bench/309/48h-raises.txt` and `bench/309/48h-spoken.txt`.

no-row-moved: a read of the live store only; sections 3 and 4 describe the
agenda and the inner life exactly as they ran, so no audit row changed.

## 1. The answer

**The agenda drives the topic, and the inner voice's proposal spool is
dormant.** Every one of the 23 unprompted lines the robot spoke in the window
came from an agenda item (C4, C5, C9); the spool contributed none, and has
contributed none since 2026-10-06.

**The idents were EQUAL and DISTINCT, both, and the brief's hypothesis is the
larger half.** Of 23 raises, 12 are a repeat of an ident already raised (the
same-day rule leaking), and 10 of the 11 distinct idents are one of only two
topics (the rule's blind spot). What Ryan hears is one topic arriving under up
to six different idents, each of which is itself re-raised about 1.7 times a
day for as long as five days.

**The one mechanism underneath both:** `loom` re-runs every 900 s and arms a
NEW curiosity row each time until it holds four (`loom.ARM_CAP = 4`,
`/health.mind.reflective.phases.loom.refractory_s = 900.0`, C12). Four runs in
an hour over the same day's material produce four near-duplicate realizations.
Each becomes its own agenda item, because `Item.ident()` is
`origin:target:slug(subject)[:48]` and the subject of a loom or reverie item is
the curiosity's STORE KEY — `curiosity.loom-1a181bd2ecf` — not its text. The
agenda therefore has no notion of a topic at all, only of a key.

## 2. Step 1: the writer of the row an unprompted turn leaves

Followed `social/perform.py`'s `_mark_raised` and `deliver.py`'s
`respool_or_consume` to the rows they write, and read `turns.source` at its
writer (`turn/states.py:ROBOT_TURN_SOURCES`), never assumed:

| path | what it writes | 48 h | all-time |
|---|---|---|---|
| agenda raise, speech (`perform.py:_mark_raised` → `agenda.log_lifecycle`) | `ledger source='social'`, `$.event='agenda.raised'`, `$.agenda_ref` | 23 | 149 |
| the same act (`perform.py:rows_act`) | `social.act`, `kind='remark'`, `$.origin` | 23 delivered, 15 not | 149 delivered, 190 not, of the origin-tagged rows |
| the directive turn (`SOCIAL_TRIGGER` → `SOCIAL_SOURCE`) | `turns` `role='user'`, `source='social'` | 23 | 344 |
| the spool deliver turn (`deliver.py:deliver_turn`) | `turns` `source='iv_proposal_deliver'` + `source_proposal_run` | **0** | 0 source rows, 20 `source_proposal_run` |
| the spool proposer turn | `turns` `source='iv_proposal'` | **0** | **0** |
| `respool_or_consume`'s outcome | nothing in the store | — | — |

`SELECT DISTINCT role, source` with counts is C1. The discriminating field is
`turns.source` on the `role='user'` row: the robot's own spoken reply is
`role='assistant'` with `source` NULL on every path, so the robot's impulse is
identified by its directive row, not by the assistant row.

ABSENT, not zero: `iv_proposal` and `iv_proposal_deliver` are legal values of
the `turns.source` CHECK constraint and have **never** been written (0
all-time, C1). The 20 assistant rows that carry `source_proposal_run` are the
whole history of path (a) producing a turn at all (16 of the 20 spoken), the
last on 2026-10-06T15:01:30.239Z (C2). `mind.proposal.moment`, `.reflective` and `.ritual` are each the literal
`{}` (2 bytes), last written 2026-10-06, 2026-10-03 and 2026-09-07 (C3), and
`/health.mind.proposals.made` is 0 on the live child, pid 4168946 since
2026-10-29T20:39:59Z (C12). So **step 2's spool question has no population**:
no reflective proposal was re-spooled or consumed silent in the window, and
`respooled(n)` has no store writer at all — the outcome is returned to the
tick's dict and counted on `MindLoop.counters`, which only `/health` reads.

## 3. Step 2: the repetition read

23 raises, 11 distinct `agenda_ref`s (C6). Resolved to their curiosity keys and
question text by `bench/309/resolve_refs.py`, which rebuilds the sha from every
`curiosity.*` key through the production `candidates.ref_for` and
`agenda.Item.ident()` rather than a second speller; 36 of the 51 all-time refs
resolve, the rest belong to arms already pruned from `state`.

By subject, as the planning session's eye reads the question text:

| topic | raises | distinct idents | path |
|---|---|---|---|
| the Samsung consent paradox — two devices, each with its own honest permission, together something neither asked for | 12 | 4 (2 reverie, 2 loom) | agenda |
| the robot's own cycle of dozing and waking, as a mirror of that story | 10 | 6 (all loom) | agenda |
| moral agency and AI exemptions | 1 | 1 (inner_life) | agenda |

22 of 23 raises are two topics. The one subject, quoted once, from
`curiosity.loom-1a181bd2ecf`: *"The robot's recurring cycle of dozing and
waking mirrors the fragmented, disjointed nature of the consent failures it is
analyzing in the Samsung story."* Its two siblings, armed 15 and 30 minutes
later, say the same thing in different words and are different idents.

**Where the idents were EQUAL** — one item re-raised past the same-day rule, 12
of the 23 raises. How: `agenda.due` refuses an item when `spent_today(ident)`
is true, and `spent_today` reads `state.mind.agenda.raised[ident]`. But the
item's shelf is one day (`SHELF_LIFE_S['loom'] = 86400.0`) while the curiosity
arm behind it lives five (C10), and `agenda.sweep` deletes the raised mark with
the item it drops ("the decline marks of items that are gone go with them").
`agenda.collect` runs every ten minutes (285 `agenda_collect` rows in the
window, mean gap 606.3 s, C4), re-offers the still-live arm, and
`add` appends it with a FRESH `created_ts`. The mark is gone, so the item is due
again inside the same local day. Measured: of 117 (ref, local day) pairs,
32 carry TWO raises (C7) — 27%. And ref `51808c733efbacc3` has **one**
`agenda.created` row, **five** `agenda.expired` rows and **ten**
`agenda.raised` rows, the second raise of each day falling between 8 minutes
and 2 h 21 min after that day's expiry (C8). No creation row marks the resurrections because
`collect` takes its `before` set BEFORE the sweep, so an item swept and
re-offered in one tick reads as one that was already there.

**Where the idents were DISTINCT** — the rule's blind spot, and it is the
brief's hypothesis confirmed in a sharper form than the brief states it. The
brief supposed two PHRASINGS of one topic. What the store holds is two STORE
KEYS: `loom.agenda_items` sets `subject=key` and `as_row` slugs it, so the
stored subject is `curiosity loom 1a181bd2ecf`. `Item.ident()` is built from
that, so the ident is an opaque minted id. Two phrasings cannot collide even in
principle, and neither can two arms whose text is identical. **A same-day rule
over the SUBJECT, as the brief sketches it, would therefore not fix this**: the
subject of the repeating items is not the topic. It would have to key on the
curiosity's `question` text or on something derived from it.

## 4. Step 3: what the frame carried

The topic reaches the model through `store_key`, not through the subject.
`loom.agenda_items` persists `store_key` (task 219 step 1) and
`residents.note_for_key` resolves it at the act site to the curiosity row's own
`question`; `perform.py` forwards `subject`, `origin`, `store_key` and `note`.
So the same curiosity row appears in every run that raises that ident, and
near-identical rows appear in the runs that raise its siblings — which is why
the words repeat and not only the topic: of the 23 spoken lines, 20 are
distinct texts and 3 of them are spoken **twice, byte-identically** (C9),
against 257 lines and 248 distinct all-time. All three pairs are two DIFFERENT
idents, and one crosses origins: 2026-10-28T16:50:01.287Z (loom
`8df2b3eb97e201dc`) and 2026-10-28T17:51:47.300Z (reverie `541ce98c053d065d`)
are the same 9,340 ms utterance, word for word.

A fourth contributor, not counted above because it leaves no `agenda.raised`
row: 15 `remark` rows in the window have `delivered=0` (14 loom, 1 reverie,
C5). `_mark_raised` is gated on `spoke` by design, so an item admitted and then
answered `STAY_SILENT` spends no day and is immediately eligible again. In the
window that is 15 further attempts at the same two topics.

ABSENT: `agenda.declined` has never been written (0 all-time, C4), so
`Decider._drop` — the other writer of the spent-today map — has never spent an
item's day. The same-day rule has had exactly one live writer since task 213.

## 5. What a fix would have to change (options, not built)

1. **Dedup at the arm, not at the agenda** (smallest, highest yield). `loom`
   and `reverie` fill `ARM_CAP = 4` from one evening's material because nothing
   compares a new realization to the live ones. A similarity or referent check
   before `arm_curiosity` writes — `deliver.referent`/`tokens` already exists in
   the tree for exactly this job — would stop four near-duplicate idents from
   ever being minted. Fixes the distinct-ident half at the source.
2. **Keep the raised mark past the item.** `sweep` drops `raised[ident]` with
   the item; the comment's reason (a re-minted id inheriting yesterday's
   refusal) no longer holds, because these idents are stable across the
   resurrection. Keeping the mark for the day, or keying `spent_today` on the
   curiosity key rather than on the agenda row's presence, closes the 32
   same-day doubles.
3. **Give the item the arm's shelf.** `SHELF_LIFE_S['loom'] = 86400` against a
   five-day arm is what creates the daily expire/re-add churn in the first
   place; one number, and the expiry stops resetting the rule.
4. **Tell the model what it already said today.** The frame carries the one
   `note` and nothing about the day's other raises, so it cannot avoid
   repeating itself even when it would.
5. **A topic-level cooldown.** Anything keyed on the curiosity `question` (a
   hash of its referent tokens) rather than on `Item.ident()`. This is the only
   option that also covers the 15 `delivered=0` retries.

Not recommended as stated in the brief: a same-day rule over `subject`. See
section 3 — the subject of the repeating items is an opaque store key.

## 6. Instrument notes

- Every windowed count in this file is printed beside its all-time control, and
  the two ABSENT readings (the spool; `agenda.declined`) are named ABSENT
  rather than zero, with the writer followed to its call site in each case.
- The phantom `user`/`voice` row at 2026-10-29T18:40:25.984Z sits inside the
  window but in no population here: every count above is over `source='social'`
  directive rows, `role='assistant'` replies joined to them, or `ledger`
  `source='social'` rows. No figure in this file is about Ryan's turns.
- `bench/309/resolve_refs.py` and `resolve_all_refs.py` import `mind.agenda`
  and `mind.candidates` from the live tree with `PYTHONPATH` over the four src
  dirs and assert `agenda.__file__` under
  `/home/ryan/Repos/Hexapod/mind/src/`; they open the store read-only
  (`?mode=ro`) and never call `Store.open`.
