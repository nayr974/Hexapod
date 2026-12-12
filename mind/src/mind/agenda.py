"""TASK 137, plan E1: the agenda -- what the robot means to raise, and when.

WHAT AN ITEM IS. One thing the robot intends to bring up, with everything needed
to decide WHEN: its subject, who it is about, which faculty wants it, the kind of
moment that suits it, how long it stays worth raising, and an optional must-by.
Design 3.5's list, and nothing beyond it.

**AN ITEM IS NOT A CANDIDATE.** A candidate (`candidates.py`, D1) is a want the
gate is deciding about RIGHT NOW and its shelf life is bounded by the held queue's
900 s; an item persists for DAYS and is a reason to make a candidate when its
moment arrives. The same type for both would have to obey the shorter bound, and
`Candidate.__post_init__` refuses a shelf life past the queue's TTL for a good
reason -- so `to_candidate` is the crossing, and it is the only one.

**NO WORDS.** `subject` is the producing faculty's own ID, which is a slug; an
intention's `do` and its `quote` (Ryan's words, `intentions.py:195`) stay in that
faculty's row where they already are. Raising an item is E2's job and the words
are the model's at that moment. An item that carried a sentence would put Ryan's
phrasing into a second place and into this module's ledger rows, and design 3.9's
line is that the social rows carry kinds, times and counts.

**STATE ROWS, NOT A TABLE** (ruled 2026-10-02 with the planning session, on
gx10-2's reading): every mind faculty persists as one `state` row of JSON
(`intentions.py:79`, `rituals.py:73`), D1's candidates have no table at all, and a
new table would put the item list in front of the console and recall by default,
which is the opposite of what design 3.9 asks for.

**THE SPOOL IS NOT TOUCHED.** Plan E1 said "the proposal spool's rows migrate";
that was withdrawn as written, because the spool is the inner voice's live
propose/pick/deliver path (`loop.py:406,627,660,690,879`) and rituals' double-greet
guard (`rituals.py:427`), and `docs/contracts/store.md:932-938` freezes its three
keys as a RULE. Migration 0019 COPIES any unexpired spooled proposal in as an item
with `origin="spool"` so nothing in flight is lost, and the spool goes on working.
Moving those rows would have changed the knob-off path at the landing restart,
which is not what a knob is for.
"""

from __future__ import annotations

import contextlib
import contextvars
import logging
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from . import cooling, reach, sighting, talk_items, worth
from .candidates import QUEUE_TTL_S, Candidate, ref_for
from .common import (
    DEFAULT_TZ,
    append_ledger,
    as_float,
    as_int,
    iso,
    local_date,
    pressure,
    pressure_clears_at,
    read_state,
    row_memo_for,
    slug,
    state_key,
    write_state,
)

log = logging.getLogger(__name__)

WRITER = "mind.agenda"
STATE = "mind.agenda"
#: THE `social` SOURCE, not a new one. Migration 0018's own header admits it for
#: "the rows of the social-autonomy layer (`social-autonomy-design.md` 3.2 to
#: 3.9)", and the agenda is 3.5 -- inside that range. A twenty-seventh source
#: would be a full `ledger` rebuild (0018's cost note) to say the same thing.
LEDGER_SOURCE = "social"
STATE_VERSION = 1

#: THE MOMENTS AN ITEM CAN ASK FOR. **A DELIBERATE DUPLICATE** of
#: `brain/social/rows.py`'s `OPENING_KINDS`, held equal by
#: `test_agenda.py::test_the_moments_match_the_scenes_opening_kinds` -- the same
#: arrangement as `brain/row_keys.py` and `perception/row_keys.py`, and for the
#: same reason: `mind/` imports nothing from `brain/`, so one of the two has to
#: carry a copy, and an untested copy is how two spellings of one set drift.
MOMENT_ATTENTIVE = "attentive_episode"
MOMENT_ARRIVAL = "arrival"
MOMENT_PAUSE_AFTER_SPEECH = "pause_after_speech"
MOMENT_AMBIENT_GATE = "ambient_gate"
MOMENT_ACTIVITY_CHANGE = "activity_change"
#: BRIEF 455 (4): he is present and has gone quiet (his focus band crossed into
#: `silent` with no turn in flight). A full occasion, so a want can be spent.
MOMENT_QUIET_SETTLED = "quiet_settled"
#: BRIEF 458 (3): a thought strong enough to ask the gate now (`mind.attention`
#: `opens_now`) -- strength 7 or more, or any `connect`.
MOMENT_NOTICED = "noticed"
OPENING_MOMENTS: tuple[str, ...] = (
    MOMENT_ATTENTIVE, MOMENT_ARRIVAL, MOMENT_PAUSE_AFTER_SPEECH,
    MOMENT_AMBIENT_GATE, MOMENT_ACTIVITY_CHANGE, MOMENT_QUIET_SETTLED,
    MOMENT_NOTICED,
)
#: An item that suits any opening says so rather than listing five. It is not a
#: sixth opening and the equality test above excludes it by name.
MOMENT_ANY = "any"
#: The VOCABULARY: every opening the scene can name, plus `any`. It is what
#: `OPENING_KINDS` is held equal to and it is NOT what an item may be set to --
#: that is `RAISE_MOMENTS` below (BRIEF 376).
MOMENTS: tuple[str, ...] = (*OPENING_MOMENTS, MOMENT_ANY)

#: BRIEF 375: THE MOMENTS THE ONE RAISER ASKS `due` WITH. The agenda's items
#: reach speech through `brain.social.moment`'s `_agenda_candidates`, which
#: passes `_opening_kind(scene)` -- an attentive episode when somebody is
#: attending, `any` otherwise, and nothing else (held equal by
#: `tests/rules/test_375_...` and `test_376_...`).
#:
#: **BRIEF 376: AND THE ONLY MOMENTS AN ITEM MAY BE SET TO.** `Item` refuses
#: any other, `mind.say`'s schema and prompt offer exactly these, and the inner
#: life's IDEA vocabulary is these; an item already in state on another moment
#: is set to `any` at `load` (`EVENT_MOMENT_ANY`). There is NO arrival raiser:
#: the arrival greeting (`mind_loop/presence.py`, 357) never reads the agenda,
#: and `rituals.claim` runs only in `social/perform.py` AFTER the gate chose an
#: item this raiser offered. A raiser that asks at another opening adds that
#: opening HERE, and every writer offers it from that day.
#: BRIEF 455: `quiet_settled` is the third -- the raiser asks at it on a tick
#: whose openings carry one (`moment._opening_kind`'s `kinds`).
#:
#: BRIEF 458 (3): `noticed` IS THE FOURTH. A thought of strength 7 or more, or
#: any `connect`, writes a `social.opening` of that kind so the gate is asked
#: at once (`mind.attention.opens_now`); the raiser asks `due` with it and an
#: `any` item is due at it.
RAISE_MOMENTS: tuple[str, ...] = (
    MOMENT_ATTENTIVE, MOMENT_QUIET_SETTLED, MOMENT_ANY, MOMENT_NOTICED,
)

#: HOW LONG AN ITEM STAYS WORTH RAISING, by the faculty that wrote it, DERIVED
#: from each faculty's own horizon rather than chosen here -- a second set of
#: numbers is a second thing to keep in step:
#:
#: * `intention`: `intentions.MAX_AGE_DAYS` is 14, the age at which that faculty
#:   sweeps an open intention away, so an item about one cannot outlive it.
#: * `ritual`: one day. A ritual's own cooldown is `daily` or `per_return`
#:   (`rituals.py:202-203`), so an item that survived the day would be raised
#:   against a cooldown that had already reset -- the habituation rule's own
#:   window is the item's.
#: * `becoming`, `loom`, `reverie`: one day. All three are NIGHTLY faculties
#:   (`loom.nightly`, `reverie.nightly`); what last night produced is today's to
#:   raise, and tomorrow night produces its own.
#: * `spool`: migration 0019's carry-over only, at the reflective row's own
#:   1800 s TTL (`deliver.ROWS`), because that is the TTL the proposal was
#:   written under and the migration must not extend it.
DAY_S = 86400.0
SHELF_LIFE_S: dict[str, float] = {
    "intention": 14 * DAY_S,
    "ritual": DAY_S,
    "becoming": DAY_S,
    #: **RESULTS 309 OPTION 3, AND IT IS THE ARM'S LIFE AND NOT A DAY.** A day
    #: here against `loom.ARM_TTL_S`'s five is what created the daily
    #: expire/re-add churn 309 measured: `sweep` drops the item at 24 h,
    #: `collect` ten minutes later re-offers the STILL-LIVE arm, `add` appends
    #: it with a fresh `created_ts`, and the same-day mark went with the item.
    #: Ref `51808c733efbacc3` has one `agenda.created` row, FIVE
    #: `agenda.expired` rows and TEN `agenda.raised` rows; 32 of 117 (ref, local
    #: day) pairs carry two raises. Matching the arm means the item and the
    #: thing it points at end together, so the expiry stops resetting the rule.
    #:
    #: Duplicated from `loom.ARM_TTL_S` and `reverie.ARM_TTL_S` because those
    #: modules import THIS one -- the same forced duplication
    #: `inner_life.IDEA_SHELF_LIFE_S` carries two entries below, and held equal
    #: by the same kind of test.
    "loom": 5 * DAY_S,
    "reverie": 2 * DAY_S,
    "spool": 1800.0,
    #: TASK 213 step 2b: SIX HOURS, AND THIS ENTRY IS THE TABLE AGREEING WITH THE
    #: WRITER RATHER THAN DECIDING FOR IT. `inner_life.py:821` passes
    #: `shelf_life_s=IDEA_SHELF_LIFE_S` on every item it mints, and `Item.shelf`
    #: prefers the item's own, so this number is never the one consulted on that
    #: path. It is here because `ORIGINS` is `(*SHELF_LIFE_S,)` and an origin
    #: absent from it is an UNDECLARED origin -- which is what 2b found.
    #:
    #: **IT IS NOT A DAY, AND THE BRIEF SAID IT WOULD BE.** Brief 213 step 2b
    #: ruled this equal to `reverie`'s on the premise that inner-life items "take
    #: the default shelf (86400 s) ... by fallback"; driven, they do not -- the
    #: explicit 21600 wins and always has. Writing a day here would have put a
    #: number in this table that no item ever has, which is the
    #: comment-that-disagrees-with-its-code fault that cost task 211 its whole
    #: step 2b. The VALUE half of that ruling was right and is applied below.
    #:
    #: The duplication with `inner_life.IDEA_SHELF_LIFE_S` is forced: `mind/`
    #: cannot import `brain/`. Held equal by a test that imports both, the same
    #: bargain `brain/row_keys.py` and `perception/row_keys.py` strike.
    "inner_life": 6 * 3600.0,
    #: TASK 311: HALF AN HOUR, AND IT IS NOT AN ARM'S TTL. 310 gave loom and
    #: reverie their arm's life because those faculties HAVE arms and the
    #: shorter shelf was expiring the item under a still-live one. Expectation
    #: arms nothing: a deviation is a level `rhythm.tick` rewrites every minute
    #: while the day departs from the baseline, and a surprise is fresh for
    #: `predict.SURPRISE_FRESH_S` (360 s). So the quantity is "still current
    #: enough to raise", and 1800 s is longer than that freshness and than
    #: `collect`'s ten-minute cadence on purpose -- an item is never swept
    #: between the ticks that could raise it. `mind/expectation.py`'s module
    #: docstring carries the whole reasoning; it coincides with `spool`'s 1800
    #: and the two numbers mean different things.
    "expectation": 1800.0,
    #: TASK 324: ONE DAY, and it is `becoming`'s number for `becoming`'s
    #: reason: goals is a NIGHTLY faculty, what last night's pass settled is
    #: today's to raise, and tomorrow night settles its own.
    #:
    #: **IT IS NOT AN ARM'S TTL AND IT DOES NOT CHURN** (310's lesson, which is
    #: what made loom and reverie take five days and two). `goals.agenda_items`
    #: re-derives its one item from the live state every `collect` while the
    #: offer's two gates are open, so the item is kept alive by being re-offered
    #: rather than by its shelf; and once it is raised, `last_proactive_at`
    #: shuts the offer for three days, so the expiry fires ONCE and is not
    #: followed ten minutes later by a re-add -- the exact pair 309 measured
    #: (one `agenda.created`, five `agenda.expired`, ten `agenda.raised`).
    "goal": DAY_S,
    #: BRIEF 354: SIX HOURS, `inner_life`'s number for `inner_life`'s reason.
    #: A deliberation's bid -- what the robot wanted to talk about when it was
    #: restless, or a thing it made and might share -- is the robot's own
    #: passing reflection reaching the agenda, as an IDEA is; it is current for
    #: an evening and not for a week. `mind.relief.agenda_item` passes no shelf
    #: of its own, so this entry IS the number consulted.
    "relief": 6 * 3600.0,
    #: BRIEF 364: A DAY, AND IT IS THE CEILING THE WRITER CLAMPS TO. The
    #: deliberation (`mind.say`) asks the model for a shelf life and every item
    #: it mints carries its own (`Item.shelf` prefers it), clamped to
    #: `[say.SHELF_MIN_H, say.SHELF_MAX_H]` hours -- so this entry is the
    #: longest a deliberated want can live, and the number consulted only by an
    #: item that somehow carried none. Not `relief`'s six hours: a want about a
    #: PERSON may honestly wait for tomorrow morning's arrival.
    "deliberation": DAY_S,
    #: BRIEF 369: TWO DAYS, AND IT IS KEPT ALIVE BY BEING RE-OFFERED.
    #: `topics.agenda_items` offers a raisable topic on every `collect`, and
    #: the upsert keeps the first `created_ts`, so this is how long one worked
    #: topic stays on the list before the expire/re-add 309 measured -- at most
    #: once in two days rather than daily.
    "topic": 2 * DAY_S,
    #: BRIEF 380 (3): TWO MINUTES, AND THEN KEPT AND NEVER RAISED. A reaction
    #: is about what he JUST did; said ten minutes later it is about nothing.
    #: Past its shelf `due` refuses it as expired like any item, and `sweep`
    #: KEEPS it (`REACTION_KEPT_S`) rather than dropping it, so the record of
    #: what the robot meant to say stays on the list for the day.
    "reaction": 120.0,
    #: BRIEF 449 (5): A DAY. An asked-route curiosity's item is re-derived by
    #: `pursuit.agenda_items` on every `collect` while the question is open,
    #: and the family hold (368) is what keeps it down after a raise.
    "curiosity": DAY_S,
    #: BRIEF 458 (4): FIVE MINUTES, attention's own half-life
    #: (`route.PRESSURE_HALFLIFE_S`). A `connect` is the subconscious seeing
    #: that what just happened meets something said, asked, wanted or
    #: intended; it is worth bringing up while the event is still the present,
    #: and past that it is the touched curiosity, goal or intention that
    #: carries it, each on its own shelf. `mind.attention.connect_item` is its
    #: one writer and passes this number as the item's own.
    "connect": 300.0,
    #: BRIEF 456: A DAY, AND IT IS THE FALLBACK AND NOT THE RULE. The nightly
    #: note's shelf ends ON HIS STATE -- six hours after his first visit
    #: following the night (the 2026-11-12 ruling) -- so `mind.correspond`
    #: states it on every item (`Item.shelf` prefers the item's own) and
    #: re-derives it on each collect. This entry declares the origin and is
    #: consulted only by an item that somehow carried none.
    "night": DAY_S,
    #: BRIEF 592: TWO MINUTES, A REACTION'S. A notice is a remark on what the
    #: robot just saw (`brain.mind_loop.notice`, its one writer); said later it
    #: is about nothing, and an ordinary one simply ages out unsaid.
    "notice": 120.0,
    #: BRIEF 646: A MINUTE, the planning session's figure (spec section 6). An
    #: afterthought adds to the reply just given; past the exchange's moment
    #: it is about nothing, is dropped, and its result stays kept for his next
    #: turn (`brain.turn.afterthought`, its one writer).
    "afterthought": 60.0,
    #: BRIEF 686 (7): A DAY. A sentence that entered or left its soul is
    #: something it may say once that day or not at all (`selfhood._mint`).
    "self": DAY_S,
    #: BRIEF 730 (1): A DAY, AND THE FALLBACK. `mind.found` states each
    #: item's own shelf (a week for a question resolved by search, a day for
    #: a lookup after a talk); this entry declares the origin.
    "found": DAY_S,
    #: BRIEF 730 (3): THREE DAYS from when it is due, `followups.SHELF_S`;
    #: each item states what is left of it.
    "followup": 3 * DAY_S,
    #: BRIEF 730 (2): 36 HOURS, design 3.4's shelf for a story ("off the
    #: list 36 h after first seen"); each item states what is left of it.
    "feed": 36 * 3600.0,
    #: BRIEF 752: A WEEK, the evidence window (`interests.EVIDENCE_WINDOW_S`);
    #: each item states what is left of it.
    "interest": 7 * DAY_S,
    #: BRIEF 859: A DAY, AND THE FALLBACK. His ask that came to something is
    #: kept until told (`asked.item_for` sets `until_told`), so no shelf ends
    #: it; this entry declares the origin.
    "asked": DAY_S,
    #: BRIEF 867: A DAY, AND THE FALLBACK. A view of its own to tell is kept
    #: until told (`position.agenda_items` sets `until_told`); this entry
    #: declares the origin.
    "position": DAY_S,
}
DEFAULT_SHELF_LIFE_S = DAY_S
#: BRIEF 686 (7): the origin of what it may say of its own soul changing.
SELF_ORIGIN = "self"
#: BRIEF 646: the cooling key every afterthought carries (`Item.topic_key`):
#: ONE topic, so a follow-up he leaves unanswered cools the next follow-up
#: whatever it is about. Spelled here, its one speller; the writer
#: (`brain.turn.afterthought`) reads it.
AFTERTHOUGHT_ORIGIN = "afterthought"
AFTERTHOUGHT_TOPIC_KEY = cooling.topic_key("afterthought follow-up to its own reply")
#: BRIEF 380 (3): the reaction origin, its shelf, and how long a spent one is
#: kept. `mind.say.reaction_item` is its one writer; `brain.mind_loop.say.
#: offer_reaction` its one caller, from a scene pass of the inner life.
REACTION_ORIGIN = "reaction"
REACTION_SHELF_S = SHELF_LIFE_S[REACTION_ORIGIN]
REACTION_KEPT_S = DAY_S
#: BRIEF 382 (decisions 149, 150): A REACTION SPOKEN AT ONCE. Which of the two
#: thresholds made it immediate -- (a) its event above the strong band on both
#: novelty and salience, (b) its event's words matching a turn of the last
#: hour -- is the item's `immediate`; "" is a reaction as 380 built it. The
#: judgment is the inner life's (`inner_life.reaction_immediacy`), the bound
#: `brain.mind_loop.say.offer_reaction`'s. An immediate reaction carries a
#: `must_by` at the end of its shelf: the decider's existing immediacy, an
#: obligation, which bypasses the held queue and gets its own occasion with no
#: opening. Never a second speaker.
IMMEDIATE_STRONG = "strong"
IMMEDIATE_CONVERSATION = "conversation"
IMMEDIATE_KINDS: tuple[str, ...] = (IMMEDIATE_STRONG, IMMEDIATE_CONVERSATION)
#: The state's record of today's immediate reactions -- `{"day", "count",
#: "last_at"}` -- written by `add` in the SAME load and save that puts the item
#: on the list, so the cap and the minute bound are counted where the items
#: are and survive the cap letting a spent reaction go.
IMMEDIATE_KEY = "immediate"
#: How much of the match (b) a row and a cause carry.
IMMEDIATE_MATCH_CHARS = 160
ORIGINS: tuple[str, ...] = (*SHELF_LIFE_S,)

#: WHAT AN ITEM IS WORTH, from design section 7's starting values verbatim: "an
#: agenda item 4-12 by origin, an obligation 30". The spread inside [4, 12] is the
#: only part chosen here, and it is ordered by WHOSE want it is: a resident's
#: intention is the robot keeping its word (12), a ritual is earned and warm (9), a
#: carried-over proposal is something it already meant to say (7), and the three
#: nightly faculties are its own reflections, which are the ones it can most afford
#: to drop (6, 5, 4). Nothing is below 4 or above 12, so no origin can quietly
#: outrank an obligation.
VALUE_BY_ORIGIN: dict[str, float] = {
    #: BRIEF 686 (7): LOW, reverie's 4: the robot's own reflection about
    #: itself, the kind it can most afford to drop.
    "self": 4.0,
    "intention": 12.0,
    "ritual": 9.0,
    "spool": 7.0,
    "becoming": 6.0,
    "loom": 5.0,
    "reverie": 4.0,
    #: TASK 213 step 2b: EQUAL TO `reverie`'S, and now by declaration rather than
    #: by coincidence. Both are the robot's own reflection reaching the agenda
    #: (the planning session's judgement, recorded). Until 2b `inner_life` was in
    #: no set at all and took `DEFAULT_VALUE`, which is also 4.0 -- so this entry
    #: changes no arithmetic today and changes what happens when `DEFAULT_VALUE`
    #: moves. A value that is right by fallback is a value nobody chose, and the
    #: largest live bucket on the agenda (6 of 15) was taking one.
    "inner_life": 4.0,
    #: TASK 311: FIVE, BETWEEN LOOM AND BECOMING, and the ordering rule above
    #: is what places it: the spread is "by WHOSE want it is". A deviation or a
    #: surprise is the robot's own reading of the day -- more than a drifting
    #: reverie (4) and level with a realisation about the lived record (5),
    #: below becoming's sense of what it is turning into (6), and far below
    #: anything of HIS. Equal to loom's by declaration, as `inner_life` is
    #: equal to reverie's: both are the robot noticing something about what it
    #: has observed, and nothing here distinguishes them.
    "expectation": 5.0,
    #: TASK 324: SIX, EQUAL TO `becoming`'S, AND BY DECLARATION -- the brief's
    #: own word for it. The ordering rule above is "by WHOSE want it is", and a
    #: goal is the robot's own sense of what it is working toward, which is the
    #: same register as its sense of what it is turning into (`becoming`, 6.0)
    #: and above a realisation about the record (`loom`, 5.0) or an idle drift
    #: (`reverie`, 4.0). Nothing here distinguishes it from `becoming`: 6.1 and
    #: 4.4 are two readings of one direction, so the equality is the claim and
    #: not a coincidence to be discovered later (which is what `inner_life`
    #: taking `DEFAULT_VALUE` by fallback was).
    #:
    #: It is below every want of HIS -- an intention he stated is 12 -- which is
    #: the property the spread exists to hold.
    "goal": 6.0,
    #: BRIEF 354: FOUR, EQUAL TO `inner_life`'S AND `reverie`'S, by
    #: declaration: a bid the robot made while restless is its own reflection
    #: reaching the agenda, and nothing here distinguishes it from an IDEA.
    "relief": 4.0,
    #: BRIEF 364: FOUR, EQUAL TO `relief`'S, `inner_life`'S AND `reverie`'S, by
    #: declaration. A deliberated want is the robot's own reflection reaching
    #: the agenda -- asked about a person, but still its want and not his --
    #: so it is priced with the other reflections, below everything of HIS,
    #: and is raised on pressure, never on arrival (decision 83 by arithmetic).
    "deliberation": 4.0,
    #: BRIEF 369: FIVE, THE PRICE OF A TOPIC AT THE RAISE BAR. A topic's item is
    #: 3.0 plus 1.0 per piece of work, capped at 7.0 (`mind.topics`), and it
    #: reaches the agenda only at `BRAIN_TOPIC_RAISE_MIN_WORK` pieces (default
    #: 2) -- so the first raisable value is 5.0, level with loom's, and a topic
    #: worked past the bar names its own price (`self_priced`). Below every
    #: want of HIS; raised on pressure, never on arrival.
    "topic": 5.0,
    #: BRIEF 380 (3): NINE, BETWEEN A GOAL'S 6 AND AN INTENTION'S 12 -- the
    #: brief's own placing, and the midpoint. Above every reflection of the
    #: robot's own, because it is about something HE just did, and above rung
    #: 4's 8.0, so a reaction can be said on its own value while it is fresh;
    #: below anything he asked for.
    "reaction": 9.0,
    #: BRIEF 449 (5): NINE, RITUAL'S, the brief's own number: a question the
    #: robot holds about him or the room whose route is to ask him clears rung
    #: 4's 5.0 on its value when he is present, as a ritual does.
    "curiosity": 9.0,
    #: BRIEF 458 (4): EIGHT, THE BASE OF `8 + 0.5 x strength` -- the brief's
    #: own numbers. Every connect item names its own price
    #: (`mind.attention.connect_item`), so this entry is the one a strength-0
    #: connect would carry and the base the writer reads. It was rung 4's 8.0
    #: (5.0 since 696, so it is now over it): any connect can be said on its
    #: own value while it is fresh, as a reaction can. THE RULING (2026-11-12) CAPS it at 11.5
    #: (`attention.CONNECT_VALUE_CAP`), so even at strength 9 and 10 it stays
    #: under an intention's 12, which is a promise.
    "connect": 8.0,
    #: BRIEF 456: NINE, EQUAL TO `ritual`'S, by the brief's own placing: the
    #: night's note "clears the gate at his first look as ritual does". It is
    #: the robot's account of its own night, raised once, and below anything
    #: he asked for.
    "night": 9.0,
    #: BRIEF 592: THE TABLE'S TOP, AND A NOTICE NEVER TAKES IT. Its writer
    #: (`brain.mind_loop.notice`) asks its novelty at an obligation's price
    #: (`OBLIGATION_VALUE` x novelty), so a thing like nothing it has seen or
    #: said is worth what a promise is and the tenth sight of the mug is worth
    #: nothing; this entry declares the origin and is its `item_want` scale.
    "notice": 12.0,
    #: BRIEF 646: ELEVEN, A CORRECTION'S, the top of its kinds. The writer
    #: (`brain.turn.afterthought.VALUE_BY_KIND`) prices each item by its kind,
    #: a correction most (11), an addition less (9), a question least (7);
    #: this entry declares the origin and is its `item_want` scale, under an
    #: intention's 12 (a promise).
    "afterthought": 11.0,
    #: BRIEF 730 (1): EIGHT, design 3.4's BASE. Every item names its own
    #: value (`reach.value`: BASE x interest x fresh x new x grounded x
    #: link), so this is the scale and the base, not the price.
    "found": 8.0,
    #: BRIEF 730 (3): EIGHT, design 3.4's BASE; each item names its value.
    "followup": 8.0,
    #: BRIEF 730 (2): EIGHT, design 3.4's BASE; each item names its value.
    "feed": 8.0,
    #: BRIEF 752: EIGHT, design 3.4's BASE; each item names its value.
    "interest": 8.0,
    #: BRIEF 859: TEN, his own ask brought back (`asked.VALUE`): over a
    #: ritual (9), under the robot's own promise (12).
    "asked": 10.0,
    #: BRIEF 867: EIGHT, design 3.4's BASE (`reach.value`); each item names
    #: its value.
    "position": 8.0,
}
DEFAULT_VALUE = 4.0
#: Design section 7: "an obligation 30" -- "value enough to clear any availability
#: short of a hard gate" (3.5). It is set HERE rather than asked of the producer,
#: so a faculty cannot price its own promise.
OBLIGATION_VALUE = 30.0

#: Raising an item is SPEECH, so the lowest rung that serves one is 4 -- which
#: this task does not build (E3 does). The item says so honestly and the gate
#: refuses it with `rung_not_built` until then, which is a refusal a census can
#: read rather than a silence (136 D2's rule).
RUNG_RAISE = 4
#: An obligation's rung, design 3.5: "an obligation (a must-by) that enters at its
#: own rung (a reminder is rung 4)".
RUNG_OBLIGATION = 4

#: BRIEF 589: THE AGENDA HAS NO COUNT THAT CUTS (decisions 83 and 187: no hard
#: counters, timers or caps; pressure only). Until 589 `add` cut the list to a
#: cap of 24, oldest first; 585 found it cutting every question in the write
#: that added it (231 `agenda.created` of origin curiosity from 11-20, none
#: raised after 11-20 19:14Z) and made it count only the items that can age
#: out; it was the second count in a month to throw away what the robot meant
#: to say (568 the first). What keeps the list from growing without end is what
#: already did the work: a want decays, and an item leaves by its own rule --
#: it ages out (`sweep`: its shelf, its must-by, a spent reaction's day) or it
#: is met (`drop`: its faculty closed its row). The readers take it by want:
#: the moment is offered every due item, the highest first (`due`), and the
#: deliberation's prompt shows its `say.AGENDA_SHOWN` highest (`by_want`) --
#: a view of the list, never a cut of it.

#: A slug's bound, the same 48 `intentions.ID_CHARS` uses, so an id built from one
#: faculty's id survives the trip without being re-truncated differently here.
SUBJECT_CHARS = 48
#: TASK 219 step 1: `store_key`'s bound. The one live producer's keys are
#: `curiosity.<prefix><body>`, whose body `residents.curiosity_key` already caps
#: at 48, so 128 is headroom and cuts nothing today -- it is here so that an
#: unbounded key from some later faculty cannot grow this state row without
#: anybody noticing, which is 190's unseen-bound fault in a new place.
STORE_KEY_CHARS = 128
#: BRIEF 380: a bound event's text, as SEV wrote it (its describes run 40-120
#: characters; this is a bound, not a cut).
EVENT_TEXT_CHARS = 240

#: BRIEF 368: A SUBJECT BROUGHT UP AND NOT TAKEN UP STAYS DOWN. The family is
#: 369's topic key (`Item.family`); its state lives beside `raised` and
#: `cooling` in this one row, keyed by the family.
FAMILY_FIELD = "family"
FAMILIES_KEY = "families"
#: Days a family stays down after each raise in words he did not take up:
#: 1, then 2, 4, 8, and 14 for every one after.
COOL_STEPS_DAYS: tuple[int, ...] = (1, 2, 4, 8, 14)
#: Days a family stays down after a raise in words he DID take up, unless a
#: new piece of work on the topic is named.
TAKEN_UP_DAYS = 14
#: **BRIEF 486 (days): THE COOLING AND THE TAKE-UP ARE PRESSURE** (decisions
#: 83 and 187). A cooled family was refused for 1, 2, 4, 8, then 14 days, and
#: a taken-up one for 14, whatever an item of it wanted. Now each leaves
#: pressure halving every `FAMILY_HL_S` (12 h, the brief's day-long rule;
#: a working value) from its own stamp -- a cooling `COOL_WEIGHTS[step]` from
#: the raise he did not take up (doubling per step, as the days did), a
#: take-up `TAKEN_UP_W` from the take-up -- against the item's want
#: (`item_want`). A plain item waits 12, 24, 36, 48, 60 h through the steps
#: and 60 h after a take-up; one asked at twice its origin's waits a
#: half-life less. `until` is now the instant a plain want clears (a record;
#: `/health` and the log rows read it); the day counts above name the steps.
FAMILY_HL_S = 12 * 3600.0
COOL_WEIGHTS: tuple[float, ...] = (2.0, 4.0, 8.0, 16.0, 32.0)
TAKEN_UP_W = 32.0
#: The state names a family row can carry (`/health`, `agenda.cooled`).
FAMILY_RAISED = "raised"
FAMILY_COOLING = "cooling"
FAMILY_TAKEN_UP = "taken_up"
FAMILY_REOPENED = "reopened"
#: The table's bound: one row per subject raised, so this is a ceiling on a
#: fault, not a cut on the traffic (78 raises in 7 days, 38 keys).
FAMILIES_CAP = 256

#: BRIEF 373: THE RAW ORIGINS. Loom's and reverie's arms and the inner life's
#: IDEA are topics with no work on them (369, decision 142); since 369 none of
#: them raises anything from a single pass, but an item one of them wrote
#: BEFORE 369 stayed in this state and was spent after it (three reverie items
#: created 2026-11-04 12:11-13:31Z on a two-day shelf, raised 2026-11-05
#: 21:31-21:57Z, ledger ids 4804028, 4807425, 4809130). An item of one of
#: these origins is NEVER DUE, whatever its age; on first touch it is kept,
#: marked `superseded: topic` with one lifecycle row, and its text joins its
#: topic as 369 joins an arm. A `topic` item is origin `topic` and never raw.
RAW_ORIGINS: tuple[str, ...] = ("loom", "reverie", "inner_life")
SUPERSEDED_FIELD = "superseded"
SUPERSEDED_TS_FIELD = "superseded_ts"
SUPERSEDED_TOPIC_FIELD = "superseded_topic"
SUPERSEDED_WORK_FIELD = "superseded_work"
#: The topic state a supersede recorded when no live topic took its text.
SUPERSEDED_NO_TOPIC = "no_topic"
#: BRIEF 392: a ritual item whose condition no longer held at its raise is
#: marked `superseded: condition`; the next raise re-checks it.
#: BRIEF 486 (seconds): its hour (was `CONDITION_RECHECK_S` 3600, a window that
#: refused) is pressure: the supersede leaves `CONDITION_W` halving every
#: `CONDITION_HL_S` (the old hour, a working value; `condition_pressure`)
#: against the item's want (`item_want`), so a plain item waits about the old
#: hour and one its faculty asks twice its origin's for is re-checked at once.
SUPERSEDED_CONDITION = "condition"
SUPERSEDED_CONDITION_FIELD = "superseded_condition"
CONDITION_W = 2.0
CONDITION_HL_S = 3600.0


@dataclass(frozen=True)
class Item:
    """One thing to raise. Immutable; the agenda rewrites rows rather than edits.

    `value` is in the gate's cost units (design section 7's scale) and is the
    faculty's own claim about worth, not normalised here -- the same rule D1's
    candidates follow, and for the same reason: normalising in the producer hides
    which faculty is loud.
    """

    subject: str
    origin: str
    target: str | None = None
    best_moment: str = MOMENT_ANY
    #: None means "my origin's value", which is the usual case: a faculty states
    #: WHAT it wants and the scale belongs to the design, not to the producer.
    value_asked: float | None = None
    shelf_life_s: float | None = None
    #: An epoch second by which this must have been raised, or None. Design 3.5:
    #: an obligation "enters at its own rung ... with value enough to clear any
    #: availability short of a hard gate".
    must_by: float | None = None
    why: str = ""
    #: TASK 219 step 1: **THE PRODUCING FACULTY'S EXACT STORE KEY**, or "" when
    #: the faculty has no row to point at (becoming, intentions, rituals, the
    #: spool -- their subjects are already the words).
    #:
    #: WHY A FIELD AND NOT `meta`, AND WHY NOT `subject`. `meta` is NOT
    #: PERSISTED: `as_row` below writes ten keys and `meta` is not one of them,
    #: so loom's `meta={"curiosity_key": key}` (`loom.py:310`) died at the first
    #: `collect` and had no reader anywhere in the tree -- measured on the live
    #: store 2026-10-17, 10 key names across all 9 items, `meta` absent. And
    #: `subject` CANNOT serve: `as_row` stores `slug(subject)`, and `slug`
    #: (`common.py:156-161`) maps every non-alphanumeric run to one space, so
    #: `curiosity.loom-<hex>` is persisted as `curiosity loom <hex>` -- which
    #: space was a dot is unrecoverable, so no `state` lookup can resolve it.
    #: This field is the key VERBATIM, and it is the only thing that can be.
    #:
    #: IT IS NOT IN `ident()`. The id stays `origin:target:slug(subject)`, so
    #: adding this field renames no item, orphans no entry in the `raised` map
    #: and re-keys no upsert.
    store_key: str = ""
    #: TASK 310 (results 309 option 5): **THE TOPIC'S IDENTITY, A TOKEN HASH.**
    #: `cooling.topic_key` of the text that says what this want is ABOUT -- for
    #: loom and reverie the curiosity row's own `question`, which is the only
    #: string that says so (`subject` is the store key and `ident()` is built
    #: from it, so both are opaque minted ids: results 309 section 3).
    #:
    #: It is what the cooling table is keyed by, and the reason it is a FIELD
    #: and not re-derived at read time is the same reason `store_key` is one:
    #: the agenda has no store handle in `due` or `to_candidate`, and a second
    #: reader that resolved the curiosity row again would be the two-spellings
    #: fault. "" for a faculty whose subject is already the words, and
    #: `cooling_factor` below falls back to hashing the subject for those.
    #:
    #: IT IS NOT IN `ident()`, for `store_key`'s reason: adding it would rename
    #: every item and orphan every entry in the `raised` map.
    topic_key: str = ""
    #: BRIEF 368: **THE SUBJECT FAMILY, WHICH IS 369'S TOPIC KEY** -- the
    #: curiosity row the want draws on, through its `merged_into` pointers
    #: (`mind.topics.follow`). "" means "resolve it from `store_key` on first
    #: touch" (`stamp_families`), which is how a row written before 368 is
    #: keyed; a writer whose item draws on a topic WITHOUT a `store_key` (a
    #: research goal's finished offer) names it here. NOT IN `ident()`, for
    #: `store_key`'s reason.
    family: str = ""
    #: BRIEF 380 (3): THE SCENE EVENT A REACTION IS BOUND TO -- its `sev_event`
    #: ledger id and its text, verbatim. "" for every other origin, and absent
    #: on their rows. NOT IN `ident()`, for `store_key`'s reason. Carried to the
    #: candidate so the act's cause can name the event (`bid.cause_of`).
    event_id: str = ""
    event_text: str = ""
    #: BRIEF 382: which threshold made a reaction immediate (`IMMEDIATE_KINDS`)
    #: and, for (b), the match named -- the shared words and the turn. "" for
    #: every other item. NOT IN `ident()`, for `store_key`'s reason.
    immediate: str = ""
    immediate_match: str = ""
    #: BRIEF 392: A RITUAL'S ITEM CARRIES THE CONDITION THAT JUSTIFIED IT, and
    #: the ritual it is for -- a FIELD and not `meta`, because `meta` is not
    #: persisted (the note above) and the raise reads the stored row. "" and
    #: {} on every other origin, and both absent from its row.
    ritual_id: str = ""
    condition: Mapping[str, Any] = field(default_factory=dict)
    #: **BRIEF 505 (3): KEPT UNTIL TOLD.** "" for every item but one that is
    #: news for him (a goal's finding, `goals.finding_item`), where it names
    #: what the item is kept for (the goal). Such an item is NOT removed by
    #: age -- no shelf in `sweep`, `due` or `to_candidate`, and the cap lets
    #: every other item go first -- and leaves only by being told (dropped at
    #: the act) or by a newer item kept for the same thing (`add` replaces
    #: it; the newer carries the older's substance). Its writer decays its
    #: want instead. NOT IN `ident()`; ABSENT from every other row.
    until_told: str = ""
    #: **BRIEF 730 (3): A PRIVATE FOLLOW-UP'S FLAG** (`followups.FLAGS`:
    #: health, a person, work), "" for every other item. Carried to the
    #: candidate's meta so the gate prices it with no read of its own
    #: (`brain.social.moment.Gate._private_term`). NOT IN `ident()`; ABSENT from
    #: every other row.
    private: str = ""
    #: **BRIEF 740 (4): A REACTION'S VOICE CLASS** (`VOICE_CLASSES`: directed
    #: at it, consequential, or incidental -- his own movement or routine),
    #: set by its writer (`brain.mind_loop.say.offer_reaction`), "" for every
    #: other item and for a reaction of no class (weight 1.0, as before). Its
    #: weight multiplies the value at the candidate (`voice_weight`). NOT IN
    #: `ident()`; ABSENT from every other row.
    voice: str = ""
    #: **BRIEF 740 (1): A TOPIC'S PIECES OF WORK** (`topics.work_count`), so the
    #: candidate prices it at the tick's settings (`priced`); 0 for every
    #: other item. NOT IN `ident()`; ABSENT from every other row.
    work: int = 0
    meta: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.best_moment not in RAISE_MOMENTS:
            #: BRIEF 376: a moment no raiser asks at is an item never spoken.
            raise ValueError(f"best_moment {self.best_moment!r} is not one of "
                             f"{RAISE_MOMENTS}, the moments a raiser asks at")
        if not self.subject:
            raise ValueError("an item with no subject cannot be raised or de-duplicated")
        if ":" in self.origin:
            #: `ident()` is `origin:subject` and `person_pressure` reads
            #: that prefix, so a colon in an origin would make one faculty's mark
            #: look like another's. `slug` strips colons from the subject, which is
            #: why only this half needs the check.
            raise ValueError(f"an origin may not contain a colon: {self.origin!r}")

    @property
    def obligation(self) -> bool:
        return self.must_by is not None

    @property
    def value(self) -> float:
        """What this item is worth at the gate, in design section 7's cost units.

        An OBLIGATION is 30 whatever its origin asked for, because a must-by is a
        promise and the design prices promises, not faculties.
        """
        if self.obligation:
            return OBLIGATION_VALUE
        if self.value_asked is not None:
            return float(self.value_asked)
        return VALUE_BY_ORIGIN.get(self.origin, DEFAULT_VALUE)

    @property
    def shelf(self) -> float:
        """This item's shelf life: its own if it asked, else its faculty's."""
        if self.shelf_life_s is not None:
            return float(self.shelf_life_s)
        return SHELF_LIFE_S.get(self.origin, DEFAULT_SHELF_LIFE_S)

    def ident(self) -> str:
        """`origin:target:subject`. All three, and the test that found out why.

        Not a hash and not a counter: the id is what the same-day decline rule and
        the keyed upsert both read, so it has to be derivable from the item itself
        rather than minted, or the same want would arrive twice a day as two ids.

        **THE TARGET IS IN IT BECAUSE `origin:subject` ALONE LOSES ITEMS.** The
        first version left it out, and the per-person test caught it immediately:
        one greeting wanted for Ryan and the same greeting wanted for Sam produced
        one id, so the second upsert OVERWROTE the first and one of the two people
        silently stopped being greeted. A want is about a person as much as about a
        subject. `-` stands for an untargeted item, which is a real and different
        want from the same subject aimed at somebody.

        Nothing ever PARSES this back apart -- `person_pressure` matches the
        `origin:` prefix and then reads the row's own `target` field -- which is why
        a target containing a colon (`id:Ryan` does) costs nothing here.
        """
        target = self.target if isinstance(self.target, str) and self.target else "-"
        return f"{self.origin}:{target}:{slug(self.subject)[:SUBJECT_CHARS]}"

    def as_row(self, *, now: float) -> dict[str, Any]:
        """The stored row: the SUBJECT AS WORDS, plus numbers and stamps.

        **THIS DOCSTRING SAID "Slugs, numbers and stamps; never words" AND SAT
        ON THE LINE BELOW, which stores the subject as words.** `slug()` leaves
        "the dripping kitchen tap he mentioned" unchanged, and `ident()` above
        is the same text up to 48 characters by design (its own docstring: not
        a hash and not a counter). So the row has always carried his phrasing
        and the docstring denied it.

        That is acceptable HERE and the reason is the store, not the content:
        this is the mind's own store, which already holds `curiosity.<slug>`
        state rows keyed by his subjects, and an agenda item the robot cannot
        read is an agenda item it cannot act on. What the old wording would
        have licensed is the damage: on 2026-10-13 a ruling called `agenda_id`
        "an opaque id, ours not his" and would have copied it into a
        `social.*` row, whose rule is kinds, times and counts -- refused, and
        the held row carries a truncated sha256 `agenda_ref` resolved at the
        flush site against this store instead (results 158 §3.1). A docstring
        asserting "never words" is checked against the line that stores them
        before anything is built on it (CLAUDE.md, 2026-10-13).
        """
        return {
            "id": self.ident(),
            "subject": slug(self.subject)[:SUBJECT_CHARS],
            "origin": self.origin,
            "target": self.target,
            "best_moment": self.best_moment,
            "value": round(float(self.value), 4),
            "shelf_life_s": round(self.shelf, 1),
            "must_by": None if self.must_by is None else round(float(self.must_by), 3),
            "why": self.why,
            #: TASK 219 step 1: the producing faculty's exact store key, VERBATIM
            #: and never slugged -- the whole point of it is that `subject` above
            #: is slugged and therefore unresolvable. "" for every faculty that
            #: has no row to point at, and ABSENT on every row written before
            #: this field existed; `from_row` reads both as "no key" because
            #: both mean the same thing (there is nothing to resolve), and
            #: neither may read as "a key that would not resolve".
            "store_key": str(self.store_key or "")[:STORE_KEY_CHARS],
            #: TASK 310: the topic hash, fixed length and no content. ABSENT on
            #: every row written before this field existed, which `from_row`
            #: reads as "no topic key" -- the same rule `store_key` follows.
            "topic_key": str(self.topic_key or "")[:cooling.KEY_CHARS],
            #: THE ROW'S OWN STAMP, which every age in this module is measured
            #: from. 135's three restart faults were all a level aged against
            #: something other than the row that carried it.
            "created_ts": round(float(now), 3),
            #: BRIEF 368: ONLY WHEN THE WRITER NAMED ONE. An ABSENT `family`
            #: is what `stamp_families` resolves on first touch; a present ""
            #: is a resolved "no family" and is never looked up again.
            **({FAMILY_FIELD: str(self.family)[:STORE_KEY_CHARS]} if self.family else {}),
            #: BRIEF 380: ONLY WHEN BOUND, so no other origin's row changes shape.
            **({"event_id": str(self.event_id)[:STORE_KEY_CHARS],
                "event_text": str(self.event_text)[:EVENT_TEXT_CHARS]}
               if self.event_id else {}),
            #: BRIEF 382: ONLY WHEN IMMEDIATE, so no other row changes shape.
            **({"immediate": str(self.immediate),
                "immediate_match": str(self.immediate_match)[:IMMEDIATE_MATCH_CHARS]}
               if self.immediate else {}),
            #: BRIEF 392: ONLY ON A RITUAL'S ITEM, so no other row changes shape.
            **({"ritual_id": str(self.ritual_id)[:STORE_KEY_CHARS],
                "condition": dict(self.condition or {})}
               if self.ritual_id else {}),
            #: BRIEF 505 (3): ONLY ON AN ITEM KEPT UNTIL TOLD.
            **({UNTIL_TOLD_FIELD: str(self.until_told)[:STORE_KEY_CHARS]}
               if self.until_told else {}),
            #: BRIEF 730 (3): ONLY ON A FLAGGED FOLLOW-UP.
            **({PRIVATE_FIELD: str(self.private)[:32]} if self.private else {}),
            #: BRIEF 740 (4): ONLY ON A REACTION WITH A VOICE CLASS.
            **({VOICE_FIELD: str(self.voice)[:32]} if self.voice else {}),
            #: BRIEF 740 (1): ONLY ON A WORKED TOPIC.
            **({WORK_FIELD: int(self.work)} if self.work else {}),
        }


def from_row(row: Mapping[str, Any]) -> Item | None:
    """An `Item` back from a stored row, or None if the row cannot make one.

    Returning None rather than raising: a row written by an older build is a thing
    to skip, not a reason for the agenda to stop answering.
    """
    try:
        return Item(
            subject=str(row.get("subject") or ""),
            origin=str(row.get("origin") or ""),
            target=row.get("target"),
            #: BRIEF 376: a row on a moment no raiser asks at reads as `any`,
            #: which is what `load` rewrites it to; reading it here as well
            #: keeps a row not yet loaded from being an item that is no item.
            best_moment=raisable_moment(row.get("best_moment")),
            value_asked=as_float(row.get("value"), 0.0) or None,
            shelf_life_s=as_float(row.get("shelf_life_s")) or None,
            must_by=None if row.get("must_by") is None else as_float(row.get("must_by")),
            why=str(row.get("why") or ""),
            #: TASK 219 step 1. `.get` IS THE TOLERANCE, and it is the whole
            #: compatibility story for the 9 items live when this landed (all 9
            #: written without this key, measured read-only 2026-10-17): an
            #: absent `store_key` reads "" exactly as an empty one does, which
            #: is "this item carries no key", which is how every pre-219 item
            #: and every keyless faculty must read. There is no third state and
            #: no migration: the next `collect` rewrites loom's and reverie's
            #: rows through `as_row` with the key in them.
            store_key=str(row.get("store_key") or ""),
            #: TASK 310, and the same tolerance for the same reason: absent and
            #: "" are one state, "this item has no topic key", and the next
            #: `collect` rewrites loom's and reverie's rows with it.
            topic_key=str(row.get("topic_key") or ""),
            family=str(row.get(FAMILY_FIELD) or ""),
            event_id=str(row.get("event_id") or ""),
            event_text=str(row.get("event_text") or ""),
            immediate=str(row.get("immediate") or ""),
            immediate_match=str(row.get("immediate_match") or ""),
            ritual_id=str(row.get("ritual_id") or ""),
            condition=dict(row.get("condition") or {})
            if isinstance(row.get("condition"), Mapping) else {},
            until_told=str(row.get(UNTIL_TOLD_FIELD) or ""),
            private=str(row.get(PRIVATE_FIELD) or ""),
            voice=str(row.get(VOICE_FIELD) or ""),
            work=max(0, int(as_float(row.get(WORK_FIELD), 0.0))),
        )
    except (TypeError, ValueError):
        return None


#: BRIEF 505 (3): the row field an item kept until told carries.
UNTIL_TOLD_FIELD = "until_told"
#: BRIEF 730 (3): the row and meta field a private follow-up carries.
PRIVATE_FIELD = "private"
#: BRIEF 740 (4): the row and meta field a reaction's voice class rides in.
VOICE_FIELD = "voice"
#: BRIEF 740 (1): the row field a worked topic's count of work rides in.
WORK_FIELD = "work"
#: Design 3.5's classes. Directed at the robot (its words matching a turn of
#: his in the last hour, 382's `conversation`) and consequential (a person
#: arriving before it, 382's `strong`) weigh 1.0; incidental (his own
#: movement or routine, `worth.body_of`) weighs `prices.VOICE_INCIDENTAL`.
VOICE_DIRECTED = "directed"
VOICE_CONSEQUENTIAL = "consequential"
VOICE_INCIDENTAL = "incidental"
VOICE_CLASSES: tuple[str, ...] = (VOICE_DIRECTED, VOICE_CONSEQUENTIAL, VOICE_INCIDENTAL)


def voice_class(event_text: Any, *, immediate: str = "", entered: bool = False) -> str:
    """BRIEF 740 (4): a reaction's voice class, design 3.5's table read from
    what the writer holds: 382's `conversation` (its words match a turn of his)
    is directed; 382's `strong` or a person's arrival just before it
    (`entered`) is consequential; his own movement or routine
    (`worth.body_of`) is incidental; anything else is "" (weight 1.0). PURE."""
    from . import worth

    if immediate == IMMEDIATE_CONVERSATION:
        return VOICE_DIRECTED
    if immediate == IMMEDIATE_STRONG or entered:
        return VOICE_CONSEQUENTIAL
    if worth.body_of(event_text, "", REACTION_ORIGIN):
        return VOICE_INCIDENTAL
    return ""


def voice_weight(row: Mapping[str, Any] | Item | None,
                 prices: Mapping[str, float] | None = None) -> float:
    """BRIEF 740 (4): the voice weight on a reaction's value: the incidental
    setting for an incidental one, 1.0 for every other item. PURE."""
    from . import prices as prices_mod

    voice = (row.voice if isinstance(row, Item)
             else str((row or {}).get(VOICE_FIELD) or ""))
    if voice == VOICE_INCIDENTAL:
        return prices_mod.get(prices, prices_mod.VOICE_INCIDENTAL)
    return 1.0


#: BRIEF 740 (3): design 3.4's `consequence` on a cold ask, by its ground
#: (`worth.GROUND_FIELD`, stamped at first touch) and its kind.
CONSEQUENCE_HIS = 1.0
CONSEQUENCE_FOUND_OR_THOUGHT = 0.6
CONSEQUENCE_CAMERA = 0.3


def cold_ask(row: Mapping[str, Any] | Item | None) -> bool:
    """BRIEF 740 (3): IS THIS ITEM A COLD ASK: a question for him (origin
    `ASKED_ORIGIN`) with nothing it knows said first (every ask today; design
    3.7's `knows` lands `tell_ask`), not an obligation. BRIEF 742: a row
    whose look found his line or a source (`form` not `ask`) is not cold. PURE."""
    item = row if isinstance(row, Item) else from_row(row or {})
    if not isinstance(row, Item) and looked_form(row) not in ("", "ask"):
        return False
    return item is not None and item.origin == ASKED_ORIGIN and not item.obligation


def consequence(row: Mapping[str, Any]) -> float:
    """BRIEF 740 (3): 0.3 on the camera alone (726b's stamp); 1.0 on a told
    line of his, or when it is about a person, a plan or event, or his work
    or pastime (711's kind: his person, plan or project); 0.6 on a found or
    thought ground. PURE over the stamped row."""
    from . import worth

    if row.get(worth.CAMERA_FIELD) is True:
        return CONSEQUENCE_CAMERA
    #: BRIEF 758: overheard speech alone weighs as a thought, whatever its kind.
    if str(row.get(worth.GROUND_FIELD) or "") == worth.HEARD_GROUND:
        return CONSEQUENCE_FOUND_OR_THOUGHT
    if str(row.get(worth.GROUND_FIELD) or "") == "told" \
            or str(row.get(worth.KIND_FIELD) or "") in worth.HIS_KINDS:
        return CONSEQUENCE_HIS
    return CONSEQUENCE_FOUND_OR_THOUGHT


def priced(item: Item, row: Mapping[str, Any],
           prices: Mapping[str, float] | None) -> tuple[float, dict[str, Any]]:
    """BRIEF 740 (1, 3, 4): the item's value at this tick's settings, and what
    priced it. An obligation is untouched. A reflection origin that took its
    table price takes its setting; a new producer's self-named value is
    rescaled by its BASE setting over the default; a cold ask is the cold-ask
    base times its consequence; a reaction is times its voice weight. With
    every setting at its default the value is the item's own except on a
    cold ask (design 3.4: 5.0, not the table's 9). A worked topic is
    `min(cap, base + per_work x work)` at the tick's settings. PURE."""
    from . import prices as prices_mod

    value = float(item.value)
    terms: dict[str, Any] = {}
    if item.obligation:
        return value, terms
    if item.origin == "topic" and item.work > 0:
        value = min(prices_mod.get(prices, prices_mod.TOPIC_CAP),
                    prices_mod.get(prices, prices_mod.TOPIC_BASE)
                    + prices_mod.get(prices, prices_mod.TOPIC_PER_WORK) * item.work)
        terms["topic_work"] = item.work
    elif item.origin in prices_mod.REFLECTION and not self_priced(item):
        value = prices_mod.get(prices, prices_mod.REFLECTION[item.origin])
        terms["setting"] = prices_mod.REFLECTION[item.origin]
    elif item.origin in prices_mod.BASE:
        name = prices_mod.BASE[item.origin]
        scale = prices_mod.get(prices, name) / prices_mod.DEFAULTS[name]
        value *= scale
        if scale != 1.0:
            terms["base_scale"] = round(scale, 4)
    elif cold_ask(item) and not self_priced(item) and looked_form(row) in ("", "ask"):
        c = consequence(row)
        value = prices_mod.get(prices, prices_mod.COLD_ASK) * c
        terms["cold_ask"] = round(prices_mod.get(prices, prices_mod.COLD_ASK), 4)
        terms["consequence"] = c
    #: BRIEF 742: what it already knows makes the line less new.
    if NEW_FIELD in row:
        new = knows_new(row)
        value *= new
        terms["new"] = new
    if item.origin == REACTION_ORIGIN:
        weight = voice_weight(item, prices)
        value *= weight
        terms["voice"] = item.voice or ""
        terms["voice_weight"] = weight
    return value, terms


def kept_until_told(row: Mapping[str, Any] | Item | None) -> str:
    """BRIEF 505 (3): what this item is kept for until told, or ""."""
    if isinstance(row, Item):
        return str(row.until_told or "")
    if isinstance(row, Mapping):
        return str(row.get(UNTIL_TOLD_FIELD) or "")
    return ""


def aged_out(item: Item, created: float, now: float) -> bool:
    """Is this item past its shelf? BRIEF 505 (3): never one kept until told."""
    return not item.until_told and now - created >= item.shelf


def is_reaction(row: Mapping[str, Any] | Item | None) -> bool:
    """BRIEF 380: is this a reaction -- an item carrying something to say
    about what he just did? Such an item is exempt from 368's family hold and
    310's cooling, and kept rather than swept once its shelf is spent."""
    if row is None:
        return False
    origin = row.origin if isinstance(row, Item) else row.get("origin")
    return str(origin or "") == REACTION_ORIGIN


def is_immediate(row: Mapping[str, Any] | Item | None) -> bool:
    """BRIEF 382: is this a reaction to be spoken at once?"""
    if not is_reaction(row):
        return False
    kind = row.immediate if isinstance(row, Item) else (row or {}).get("immediate")
    return str(kind or "") in IMMEDIATE_KINDS


def immediate_today(state: Mapping[str, Any], *, now: float,
                    tz: str = DEFAULT_TZ) -> tuple[int, float | None]:
    """BRIEF 382: `(count, last_at)` of today's immediate reactions. PURE.

    `last_at` survives the day's turn, so the minute bound holds across
    midnight; the count is today's only.
    """
    record = state.get(IMMEDIATE_KEY)
    if not isinstance(record, Mapping):
        return 0, None
    last = record.get("last_at")
    last_at = float(last) if isinstance(last, (int, float)) else None
    if record.get("day") != local_date(now, tz):
        return 0, last_at
    return as_int(record.get("count")), last_at


# ------------------------------------------------------------------- the state


#: BRIEF 376: AN ITEM ALREADY IN STATE ON A MOMENT NO RAISER ASKS AT. `load`
#: sets it to `any`, keeps what it asked for under `ASKED_MOMENT_FIELD`, and
#: writes ONE `EVENT_MOMENT_ANY` row (its `best_moment` the one it asked for).
#: Nothing is deleted.
EVENT_MOMENT_ANY = "agenda.moment_any"
ASKED_MOMENT_FIELD = "asked_moment"


def raisable_moment(name: Any) -> str:
    """BRIEF 376: `name` if a raiser asks at it, else `MOMENT_ANY`."""
    text = str(name or "")
    return text if text in RAISE_MOMENTS else MOMENT_ANY


def _unraised(row: Any) -> bool:
    return isinstance(row, Mapping) and \
        str(row.get("best_moment") or MOMENT_ANY) not in RAISE_MOMENTS


def set_unraised_to_any(store: Any, state: dict[str, Any], *, now: float) -> int:
    """BRIEF 376: every item on a moment no raiser asks at, set to `any`.

    One lifecycle row per item, carrying the moment it had asked for; the
    moment itself is kept on the row. Returns how many it set.
    """
    rows = [dict(r) for r in (state.get("items") or ())]
    moved = 0
    for row in rows:
        if not _unraised(row):
            continue
        asked = str(row.get("best_moment") or "")
        row[ASKED_MOMENT_FIELD] = asked[:40]
        row["best_moment"] = MOMENT_ANY
        log_lifecycle(store, EVENT_MOMENT_ANY, ident=str(row.get("id") or ""),
                      origin=str(row.get("origin") or ""), best_moment=asked[:40],
                      now=now)
        moved += 1
    if moved:
        state["items"] = rows
    return moved


def empty_state() -> dict[str, Any]:
    return {"version": STATE_VERSION, "items": [], "raised": {},
            cooling.STATE_KEY: {}, cooling.PENDING_KEY: [], FAMILIES_KEY: {}}


def kept_ahead(store: Any) -> dict[str, Any] | None:
    """BRIEF 811: the agenda loaded ahead of the moment's tick on its worker
    thread (`MomentTask._load_agenda_ahead`), when `store` is the brain's
    read-ahead answering the loop inside that tick's `serving()` and the tick
    has not written the agenda since; else None. Duck-typed (`mind` imports
    no brain): a store with no `kept_ahead` is never one. Each caller gets its
    own state and items list; the rows are shared, and every writer here
    replaces a container rather than editing it (`mark_raised`, `add`)."""
    take = getattr(store, "kept_ahead", None)
    if not callable(take):
        return None
    try:
        got = take(STATE, "state", state_key(STATE))
    except Exception:  # noqa: BLE001 - not known is loaded here, as before
        return None
    if not isinstance(got, Mapping) or got.get("items") is None:
        return None
    return {**got, "items": list(got.get("items") or ())}


def load(store: Any, *, now: float | None = None) -> dict[str, Any]:
    #: BRIEF 811: INSIDE THE MOMENT'S `serving()` ON THE LOOP, THE AGENDA
    #: LOADED AHEAD. 809 gave the tick's drain and held join the agenda its
    #: worker loaded; every other reader there (`last_bid`, `own_line`,
    #: `thread_note`, `say.immediate_pressure`, `decide`'s drop, `perform`'s
    #: reads) loaded it again, and an item written while the prefetch ran was
    #: first touched (its record, its grounds) on the loop. All of them load
    #: here, so all are handed that one agenda; any other store loads below.
    ahead = kept_ahead(store)
    if ahead is not None:
        return ahead
    row = read_state(store, STATE)
    if isinstance(row, Mapping) and row.get("items") is not None:
        state = dict(row)
        state.setdefault("raised", {})
        #: TASK 310: the cooling table and its pending checks live beside the
        #: items, because they are facts about the same wants. Both default
        #: empty for every state row written before 310, which reads as "no
        #: topic is cool and nothing is being watched".
        state.setdefault(cooling.STATE_KEY, {})
        state.setdefault(cooling.PENDING_KEY, [])
        #: BRIEF 368: a pre-368 row has no family table; it loads with an
        #: empty one and its items are keyed on first touch.
        state.setdefault(FAMILIES_KEY, {})
        state["version"] = STATE_VERSION
        #: BRIEF 373: FIRST TOUCH OF EXISTING STATE. A raw item still on the
        #: list -- written before 369, or offered since by any path -- is
        #: superseded here, once, and the state is saved so no later load
        #: marks or logs it again. Nothing is deleted.
        if any(_unsuperseded_raw(r) for r in state.get("items") or ()):
            if supersede_raw(store, state, now=time.time() if now is None else now):
                save(store, state)
        #: BRIEF 376: the same first touch for an item on a moment no raiser
        #: asks at -- set to `any` once, saved, so no later load logs it again.
        if any(_unraised(r) for r in state.get("items") or ()):
            if set_unraised_to_any(store, state, now=time.time() if now is None else now):
                save(store, state)
        #: BRIEF 654 (4): AN ITEM DOES NOT OUTLIVE ITS RECORD. THE ONE PLACE:
        #: every reader, writer and collect of the agenda loads it here, so
        #: an item whose source record was resolved, retracted or merged
        #: leaves at the first read after that happened, and at load after a
        #: restart; saved, so no later load reads it again. No count is cut.
        if drop_closed_sources(store, state,
                               now=time.time() if now is None else now):
            save(store, state)
        #: BRIEF 668: THE GROUND IS STAMPED AT THE SAME FIRST TOUCH. An item
        #: whose only ground is a scene line about a thing carries it (and is
        #: not due until a close look saw it, `sighting.refusal`); every other
        #: item is stamped "" and is never read for it again.
        state.setdefault(sighting.LOOKS_KEY, {})
        if sighting.stamp(store, state):
            save(store, state)
        #: BRIEF 711: THE KIND AT THE SAME FIRST TOUCH. An item that stands on
        #: a curiosity carries its record's kind, the moment's time and the
        #: eyes-only reading (`worth.stamp`); the record carries its kind.
        if worth.stamp(store, state):
            save(store, state)
        #: BRIEF 887: AN ITEM DOES NOT TELL A TALK WHAT THE TALK JUST SAID.
        #: Its grounds (their turns, and whether any is not a turn) and what its
        #: line points at are stamped at the same first touch; an item whose
        #: point the robot's reply has met (or marked fulfilled) closes here,
        #: at the first read after the reply; and the talk in progress's start
        #: rides the loaded state for `due_refusal` (`talk_items.refusal`).
        at = time.time() if now is None else now
        if talk_items.stamp(store, state) + talk_items.close_met(store, state, now=at):
            save(store, state)
        state[talk_items.TALK_BEGAN_KEY] = (talk_items.talk_began(store, at)
                                            if talk_items.wants_talk(state) else None)
        return state
    return empty_state()


#: BRIEF 654 (4): the lifecycle row of an item that left with its record.
EVENT_SOURCE_CLOSED = "agenda.source_closed"


def source_of(row: Mapping[str, Any]) -> str:
    """The curiosity record an item stands on: its `store_key`, else its
    family, when either is a `curiosity.*` key; "" for an item with none, and
    for a raw item 373 already superseded (kept as the record, never due)."""
    if str(row.get(SUPERSEDED_FIELD) or "") == TOPIC_ORIGIN:
        return ""
    for name in ("store_key", FAMILY_FIELD):
        key = str(row.get(name) or "")
        if key.startswith("curiosity."):
            return key
    return ""


#: BRIEF 827 (2): `closed_why`'s reading of a record whose ask he answered.
ASK_ANSWERED_WHY = "ask_answered"


def closed_why(record: Mapping[str, Any] | None) -> str:
    """BRIEF 654 (4): why a source record no longer stands -- `resolved`,
    `retracted` or `merged` -- or "" while it does (open, pursuing, or
    archived some other way, or unread). Pure."""
    if not isinstance(record, Mapping):
        return ""
    from . import topics

    if str(record.get("status") or "") == "resolved":
        return "resolved"
    if record.get("retracted_by") is not None or \
            str(record.get("archived_why") or "") in ("retracted", "forgotten"):
        return "retracted"
    if record.get(topics.MERGED_INTO_FIELD):
        return "merged"
    #: BRIEF 827 (2): an ask from it was put to him and answered, and no work
    #: has landed on it since.
    from .curiosity import ask_answered

    if ask_answered(record):
        return ASK_ANSWERED_WHY
    return ""


def drop_closed_sources(store: Any, state: dict[str, Any], *, now: float) -> int:
    """BRIEF 654 (4): take off the agenda every item whose source record is
    resolved, retracted or merged, with one `agenda.source_closed` row each.
    Returns how many left. Never raises: an unread record keeps its item."""
    rows = list(state.get("items") or ())
    keys = {source_of(r) for r in rows if isinstance(r, Mapping)} - {""}
    if not keys:
        return 0
    why: dict[str, str] = {}
    for key in keys:
        try:
            got = store.get("state", key)
        except Exception:  # noqa: BLE001 - an unread record keeps its item
            continue
        body = got.get("json") if isinstance(got, Mapping) else None
        if isinstance(body, str):
            try:
                import json

                body = json.loads(body)
            except ValueError:
                body = None
        closed = closed_why(body if isinstance(body, Mapping) else None)
        if closed:
            why[key] = closed
    if not why:
        return 0
    kept, gone = [], []
    for r in rows:
        (gone if isinstance(r, Mapping) and source_of(r) in why else kept).append(r)
    state["items"] = kept
    for r in gone:
        log_lifecycle(store, EVENT_SOURCE_CLOSED, ident=str(r.get("id") or ""),
                      origin=str(r.get("origin") or ""), now=now, topic=source_of(r))
    return len(gone)


def is_raw(row: Mapping[str, Any] | Item | None) -> bool:
    """BRIEF 373: is this an item of a raw origin (and so not a `topic` item)?"""
    if row is None:
        return False
    origin = row.origin if isinstance(row, Item) else row.get("origin")
    return str(origin or "") in RAW_ORIGINS


def _unsuperseded_raw(row: Any) -> bool:
    return isinstance(row, Mapping) and is_raw(row) and not row.get(SUPERSEDED_FIELD)


def _supersede_text(store: Any, row: Mapping[str, Any]) -> tuple[str, list[str]]:
    """The item's curiosity key (or "") and the texts its join is tried with.

    A loom or reverie item's subject is a slug of its arm's key; the arm's
    WORDS are its curiosity row's question, so that is the text joined -- and
    joined to the topic that holds it, which is a re-derivation unless the arm
    was merged into a topic that did not already hold it. An IDEA's item has
    no key and its subject is the idea's own line.
    """
    key = str(row.get("store_key") or "")
    texts = []
    if key.startswith("curiosity."):
        from . import residents

        arm = residents._raw(store, key) or {}
        question = str(arm.get("question") or arm.get("text") or "").strip()
        if question:
            texts.append(question)
    else:
        key = ""
    subject = str(row.get("subject") or "").strip()
    if subject and not texts:
        texts.append(subject)
    return key, texts


def supersede_raw(store: Any, state: dict[str, Any], *, now: float) -> int:
    """BRIEF 373: mark every unsuperseded raw item `superseded: topic`. NONE DELETED.

    Each one's text joins its topic as 369 joins an arm (`topics.note_work`
    with `joined=True` on its own curiosity key, else `topics.join` on its
    subject): work only if it adds something the topic did not hold, else
    `rederived`. ONE `agenda.superseded` lifecycle row per item. Returns how
    many it marked.
    """
    rows = [dict(r) for r in (state.get("items") or ())]
    marked = 0
    for row in rows:
        if not _unsuperseded_raw(row):
            continue
        ident = str(row.get("id") or "")
        origin = str(row.get("origin") or "")
        topic, work = "", SUPERSEDED_NO_TOPIC
        try:
            from . import topics

            key, texts = _supersede_text(store, row)
            pass_id = f"{EVENT_SUPERSEDED}:{ref_for(ident)}"
            if key and texts:
                got = topics.note_work(store, key, texts[0], kind=topics.KIND_REFLECTION,
                                       now=now, pass_id=pass_id, writer=origin,
                                       joined=True)
                if got is not None:
                    topic, work = topics.follow(store, key), got
            if not topic and texts:
                joined = topics.join(store, texts, now=now, writer=origin,
                                     pass_id=pass_id)
                if joined is not None:
                    topic, work = str(joined["topic"]), str(joined["work"])
        except Exception:  # noqa: BLE001 - the join never keeps an item due
            log.warning("agenda: a superseded item's text did not join", exc_info=True)
        row[SUPERSEDED_FIELD] = TOPIC_ORIGIN
        row[SUPERSEDED_TS_FIELD] = round(float(now), 3)
        row[SUPERSEDED_TOPIC_FIELD] = str(topic)[:STORE_KEY_CHARS]
        row[SUPERSEDED_WORK_FIELD] = str(work)
        log_lifecycle(store, EVENT_SUPERSEDED, ident=ident, origin=origin, now=now,
                      topic=topic)
        marked += 1
    if marked:
        state["items"] = rows
    return marked


def supersede_condition(store: Any, ident: str, *, now: float,
                        detail: Mapping[str, Any] | None = None) -> bool:
    """BRIEF 392: mark one item `superseded: condition` -- KEPT, not dropped.

    The raise refused it because its ritual's condition no longer held (an
    absence of 7 h is not 48). It stays on the agenda as the record, is not
    held by `condition_pressure` (BRIEF 486), and carries what was measured. Returns
    whether a row was marked. Never raises.
    """
    try:
        state = load(store, now=now)
        marked = False
        for row in state.get("items") or ():
            if str(row.get("id")) == str(ident):
                row[SUPERSEDED_FIELD] = SUPERSEDED_CONDITION
                row[SUPERSEDED_TS_FIELD] = round(float(now), 3)
                row[SUPERSEDED_CONDITION_FIELD] = dict(detail or {})
                marked = True
        if marked:
            save(store, state)
        return marked
    except Exception:  # noqa: BLE001
        log.warning("agenda: item %s could not be marked superseded", ident,
                    exc_info=True)
        return False


def save(store: Any, state: Mapping[str, Any]) -> bool:
    return write_state(store, STATE, state, writer=WRITER)


def add(state: dict[str, Any], item: Item, *, now: float) -> dict[str, Any]:
    """Put an item on the agenda. A KEYED UPSERT by `ident()`.

    Upsert and not append, so a faculty that offers the same want on every tick
    does not fill the agenda with one subject -- the spool's own rule
    (`ivp:339-348`, "the freshest proposal of a row owns its one slot") applied to
    a list. The REPLACEMENT keeps the original `created_ts`: re-offering a want
    must not extend its shelf life, which is how an item that should have expired
    lives for ever.
    """
    row = item.as_row(now=now)
    rows = [dict(r) for r in (state.get("items") or ())]
    #: BRIEF 505 (3): A NEWER ITEM KEPT FOR THE SAME THING REPLACES THE OLDER
    #: (a newer finding for the same goal, which carries the older's words).
    if item.until_told:
        rows = [r for r in rows if r.get("id") == row["id"]
                or kept_until_told(r) != item.until_told]
    for index, existing in enumerate(rows):
        if existing.get("id") == row["id"]:
            row["created_ts"] = as_float(existing.get("created_ts"), row["created_ts"])
            #: BRIEF 373: an upsert never un-supersedes a raw item.
            #: BRIEF 376: nor forgets the moment an item had asked for.
            for name in (SUPERSEDED_FIELD, SUPERSEDED_TS_FIELD,
                         SUPERSEDED_TOPIC_FIELD, SUPERSEDED_WORK_FIELD,
                         SUPERSEDED_CONDITION_FIELD, ASKED_MOMENT_FIELD,
                         #: BRIEF 668: nor the ground its first touch stamped.
                         *sighting.ITEM_FIELDS,
                         #: BRIEF 711: nor the kind its first touch stamped.
                         *worth.ITEM_FIELDS,
                         #: BRIEF 742: nor what the last look found.
                         *LOOK_FIELDS):
                if name in existing:
                    row[name] = existing[name]
            rows[index] = row
            break
    else:
        rows.append(row)
        #: BRIEF 382: A NEW IMMEDIATE REACTION IS COUNTED HERE, in the same
        #: write that lists it (an upsert of one already listed is not new).
        if is_immediate(item):
            count, _last = immediate_today(state, now=now)
            state[IMMEDIATE_KEY] = {"day": local_date(now, DEFAULT_TZ),
                                    "count": count + 1, "last_at": round(float(now), 3)}
    #: BRIEF 589: NOTHING IS CUT HERE BY COUNT. The list stays in the order
    #: its items were made (its readers order it by want); an item leaves by
    #: its own ageing (`sweep`) or by being met (`drop`), never because others
    #: arrived after it.
    rows.sort(key=lambda r: as_float(r.get("created_ts")))
    state["items"] = rows
    return state


def drop(state: dict[str, Any], ident: str) -> bool:
    """Take one item off the agenda by its id. Returns whether it was there.

    **TASK 315: THIS MODULE COULD ADD AND SWEEP AND HAD NO WAY TO RETRACT.**
    `collect` upserts whatever each faculty offers and `sweep` drops whatever ran
    out of shelf; an item whose faculty has STOPPED offering it stays on the list
    for the whole of its shelf life, and for an intention that is FOURTEEN DAYS
    (`SHELF_LIFE_S`). Nothing in `due`'s four refusals asks the faculty whether
    the want is still live, so a `once` intention that has already been raised
    and closed would be offered again tomorrow and the same spent thing said
    again -- which is the "nothing fires twice" rule failing one layer out from
    where it is written.

    **IT IS A PRIMITIVE AND NOT A POLICY.** Whether an item should go when its
    faculty stops offering it is a question for each faculty: rituals offer only
    a due occasion and loom's items are tuned to their arm's life (results 309),
    so a blanket retraction inside `collect` would change four faculties'
    behaviour to fix one's. The one closed case today is an intention whose row
    is no longer open, and its caller is the site that closed it
    (`brain/social/perform.py::_words`).

    NO LEDGER ROW OF ITS OWN. The raise already writes `agenda.raised` and the
    faculty writes its own `fired` row with the status change; a third row
    saying the same event happened would be a vocabulary nobody needs.
    """
    rows = [dict(r) for r in (state.get("items") or ())]
    kept = [r for r in rows if str(r.get("id")) != str(ident)]
    state["items"] = kept
    return len(kept) != len(rows)


def sweep(state: dict[str, Any], *, now: float, tz: str = DEFAULT_TZ) -> list[str]:
    """Drop every expired item; return the ids dropped, for the ledger row.

    An item is expired when `now - created_ts >= shelf`, measured from the ROW'S
    OWN STAMP -- never from the process's start and never from a literal, which is
    what makes this testable under `make test-clock` instead of becoming a finding
    in nine months.

    A MISSED MUST-BY EXPIRES TOO. An obligation whose deadline has passed is not
    raised late: "I meant to tell you something yesterday" is a worse thing to
    hear than silence, and the faculty that cared still holds its own row.
    """
    kept: list[dict[str, Any]] = []
    dropped: list[str] = []
    for row in state.get("items") or ():
        item = from_row(row)
        created = as_float(row.get("created_ts"))
        if item is None or not created:
            dropped.append(str(row.get("id") or "?"))
            continue
        if aged_out(item, created, now):
            #: BRIEF 380: a reaction past its shelf is KEPT (never due again,
            #: `due_refusal`'s expiry) until `REACTION_KEPT_S`.
            if is_reaction(item) and now - created < REACTION_KEPT_S:
                kept.append(dict(row))
                continue
            dropped.append(str(row.get("id")))
            continue
        if item.must_by is not None and now >= item.must_by:
            dropped.append(str(row.get("id")))
            continue
        kept.append(dict(row))
    state["items"] = kept
    #: **RESULTS 309 OPTION 2: THE MARK OUTLIVES THE ITEM, FOR THE DAY.**
    #:
    #: This used to keep only the marks of LIVE items, and the comment said why:
    #: "or the map grows for the life of the process and a re-minted id inherits
    #: yesterday's refusal". The growth half still holds and is still handled --
    #: by the DAY, below. The re-minted-id half does not: 309 measured these
    #: idents STABLE across the resurrection (`origin:target:slug(subject)` over
    #: a curiosity store key that does not change), so the mark that was dropped
    #: was never a stranger's. What it cost: `collect` re-offers the still-live
    #: arm minutes after the sweep, the item comes back with a fresh
    #: `created_ts` and an EMPTY mark, and the same-day rule passes it again --
    #: 12 of 23 raises in 309's 48 h window, 32 of 117 (ref, day) pairs doubled.
    #:
    #: So: today's marks are kept whether or not their item survived, and every
    #: mark from an earlier day goes. The map is then bounded by one day's
    #: raises rather than by the life of the process, which is the bound the old
    #: comment was reaching for, and a re-minted ident is still spent today.
    live_ids = {str(r.get("id")) for r in kept}
    today = local_date(now, tz)
    raised = {k: v for k, v in (state.get("raised") or {}).items()
              if k in live_ids or v == today}
    state["raised"] = raised
    #: BRIEF 485 (3): the raise stamps are kept while live or while their
    #: pressure can still hold a want (`RAISE_KEPT_S`), by the same reasoning.
    state[RAISED_AT_KEY] = {k: v for k, v in (state.get(RAISED_AT_KEY) or {}).items()
                            if isinstance(v, (int, float)) and not isinstance(v, bool)
                            and (k in live_ids or now - float(v) < RAISE_KEPT_S)}
    #: TASK 310: the cooling table is bounded the same way -- by what is still
    #: live or still being watched, never by the life of the process.
    #: BRIEF 646: and the afterthought's one key, which every follow-up shares
    #: and none outlives by more than its minute: it is the follow-ups' own
    #: record of going unanswered, so it is kept between them.
    #: **BRIEF 716: BY THE ONE SPELLER OF THE KEY** (`key_for`). The row's
    #: `topic_key` field alone was read here, so every item that had none (an
    #: asked curiosity, a connect, a goal: the key is the subject's hash) lost
    #: its cooling at the next sweep, ten minutes after it was cooled -- one of
    #: the reasons 708 found cooling flipped nothing.
    keys = []
    for r in kept:
        item = from_row(r) if isinstance(r, Mapping) else None
        keys.append(key_for(item) if item is not None else str(r.get("topic_key") or ""))
    cooling.prune(state, [*keys, AFTERTHOUGHT_TOPIC_KEY])
    return dropped


# --------------------------------------------------- the two habituation rules

#: **BRIEF 485 (3): THE ONCE-A-DAY FAMILY IS PRESSURE** (decisions 83 and 187;
#: 484's shape, `mind.common.pressure`). Three rules refused on the calendar
#: day: an item raised today (`spent_today` in `due_refusal`), its family raised
#: today (`family_blocked`'s "today"), and an origin's one raise for a person
#: today (`once_per_day_per_person`, pursuit's). Each is now the pressure the
#: last raise leaves -- `RAISE_W` halving every `RAISE_HL_S` (12 h, as 484's
#: goal step; working values), continuous across midnight -- against the
#: item's want (`item_want`: its value, cooled, over its origin's own, so a
#: plain item waits the half-life and one its faculty values at twice its
#: origin clears at any time). The day map (`raised`) is still written, a
#: record its readers keep; no refusal reads it. A reaction is still said once
#: (an identity, not a day: `was_raised`). The cooling steps and the 14-day
#: take-up are 368's and 310's, not this family.
RAISED_AT_KEY = "raised_at"
RAISE_W = 2.0
RAISE_HL_S = 12 * 3600.0
#: Four half-lives: what is left (0.125) holds no item at its origin's value.
RAISE_KEPT_S = 4 * RAISE_HL_S
RAISE_HELD_BY = "raise_pressure"


def raised_at(state: Mapping[str, Any], ident: str) -> float | None:
    """BRIEF 485 (3): the epoch second this item was last raised, or None."""
    value = (state.get(RAISED_AT_KEY) or {}).get(ident)
    return float(value) if isinstance(value, (int, float)) \
        and not isinstance(value, bool) else None


def was_raised(state: Mapping[str, Any], ident: str) -> bool:
    """BRIEF 485 (3): has this item been raised (said or declined) at all while
    its mark is kept? A reaction's said-once, which is no day."""
    return raised_at(state, ident) is not None or bool(raised_day(state, ident))


def item_want(state: Mapping[str, Any], row: Mapping[str, Any], *, now: float) -> float:
    """BRIEF 485 (3): the item's want against its raise pressure: its value,
    cooled (310), over its origin's own value (`VALUE_BY_ORIGIN`). 1.0 for a
    plain item; a faculty's `value_asked` above its origin's is a stronger one."""
    item = from_row(row)
    if item is None:
        return 0.0
    base = VALUE_BY_ORIGIN.get(item.origin, DEFAULT_VALUE) or DEFAULT_VALUE
    return float(item.value) * cooling_factor(state, row, now=now) / float(base)


#: **BRIEF 641 (2): HE ASKED, AND IT IS THE SAME QUEUE.** Asked directly what
#: is on its mind, the reply is told the ONE item the decider would raise next
#: (`invited_pick`) and, when the reply is on it, that is recorded as the
#: agenda raising the item (`mark_raised`, the ledger's `agenda.raised` with
#: origin `invited`), so the decider does not bring it to him again
#: unprompted, 310's cooling reads his response to it, and 502's held reading
#: sees it as spoken (the reply's own `turns` row). Not an item origin: no
#: item is ever written under it, so it is not in `ORIGINS`.
INVITED_ORIGIN = "invited"
#: **BRIEF 633 (1): TAKEN UP INSIDE A LIVELY REPLY.** While the talk is lively
#: the reply may go on to an item on its mind; a reply that did is the agenda
#: raising that item, under this origin (`mark_raised`, `agenda.raised`). Not
#: an item origin either, for `INVITED_ORIGIN`'s reason.
TAKEN_UP_ORIGIN = "taken_up"
#: `{ident: epoch}` of the items an invited reply raised: the pressure
#: `invited_pick` reads (`RAISE_W`, `RAISE_HL_S`), so the next invitation
#: offers the next item rather than the one just told. Kept `RAISE_KEPT_S`.
INVITED_AT_KEY = "invited_at"


def invited_pick(state: Mapping[str, Any], *, now: float) -> dict[str, Any] | None:
    """BRIEF 641 (1): the ONE item the decider would raise next when HE asks:
    the highest want (`by_want`, the decider's own order), with the items the
    decider HOLDS included -- the last raise's pressure, a family's hold, a
    cooling, the opening's moment, since his asking is the moment. Left out:
    a raw (superseded) item, one past its shelf, a reaction (about what he
    just did, not his question), and one an invited reply told him lately.
    PURE; None when there is none."""
    rows: list[dict[str, Any]] = []
    for row in state.get("items") or ():
        if not isinstance(row, Mapping) or is_raw(row):
            continue
        item = from_row(row)
        created = as_float(row.get("created_ts"))
        if item is None or not created or aged_out(item, created, now) \
                or is_reaction(item):
            continue
        #: BRIEF 668: his asking does not make an unlooked thing askable.
        if sighting.refusal(state, row):
            continue
        if item.must_by is not None and now >= item.must_by:
            continue
        ident = str(row.get("id") or item.ident())
        told = (state.get(INVITED_AT_KEY) or {}).get(ident)
        if isinstance(told, (int, float)) and not isinstance(told, bool) and pressure(
                float(told), now=now, weight=RAISE_W, half_life=RAISE_HL_S) \
                > item_want(state, row, now=now):
            continue
        rows.append(dict(row))
    ranked = by_want(state, rows, now=now)
    return ranked[0] if ranked else None


def mark_invited(state: dict[str, Any], ident: str, *, now: float) -> dict[str, Any]:
    """BRIEF 641 (2): an invited reply told him this item (beside
    `mark_raised`, in the same save). Stamps older than `RAISE_KEPT_S` go."""
    stamps = {k: v for k, v in (state.get(INVITED_AT_KEY) or {}).items()
              if isinstance(v, (int, float)) and not isinstance(v, bool)
              and now - float(v) < RAISE_KEPT_S}
    stamps[str(ident)] = round(float(now), 3)
    state[INVITED_AT_KEY] = stamps
    return state


def raise_pressure(state: Mapping[str, Any], row: Mapping[str, Any], *, now: float) -> float:
    """BRIEF 485 (3): the larger of the item's own last raise and its family's
    (`spent_ts`, any wording by any writer), as `mind.common.pressure`. PURE."""
    item = from_row(row)
    ident = str(row.get("id") or (item.ident() if item else ""))
    own = pressure(raised_at(state, ident), now=now, weight=RAISE_W, half_life=RAISE_HL_S)
    family = str(row.get(FAMILY_FIELD) or "")
    fam = family_row(state, family) if family else {}
    spent = fam.get("spent_ts")
    if not isinstance(spent, (int, float)) or isinstance(spent, bool):
        spent = None
    return max(own, pressure(spent, now=now, weight=RAISE_W, half_life=RAISE_HL_S))


def condition_pressure(row: Mapping[str, Any], *, now: float) -> float:
    """BRIEF 486: what a `superseded: condition` mark leaves on the item's next
    offer (was `CONDITION_RECHECK_S`'s hour), as `mind.common.pressure`. PURE."""
    at = row.get(SUPERSEDED_TS_FIELD)
    if not isinstance(at, (int, float)) or isinstance(at, bool):
        return 0.0
    return pressure(float(at), now=now, weight=CONDITION_W, half_life=CONDITION_HL_S)


def person_pressure(state: Mapping[str, Any], *, origin: str, target: str | None,
                    now: float) -> float:
    """BRIEF 485 (3): what this faculty's last raise for this person leaves on
    its next (was `once_per_day_per_person`). Per (origin, target), not per
    item -- design 3.5's double-greet -- so a different item of the origin for
    the same person is pressed too. `target` None: any of the origin's. PURE."""
    prefix = f"{origin}:"
    rows = {str(r.get("id")): r for r in state.get("items") or ()}
    out = 0.0
    for ident, at in (state.get(RAISED_AT_KEY) or {}).items():
        if not str(ident).startswith(prefix):
            continue
        if target is not None and (rows.get(str(ident)) or {}).get("target") != target:
            continue
        if isinstance(at, (int, float)) and not isinstance(at, bool):
            out = max(out, pressure(float(at), now=now, weight=RAISE_W,
                                    half_life=RAISE_HL_S))
    return out



def raised_day(state: Mapping[str, Any], ident: str) -> str:
    """The local date this item was last raised, or `""`. Never a timestamp.

    A DATE AND NOT AN EPOCH, deliberately: the rule is "not again the same day",
    which is a question about the calendar in `America/Vancouver` and not about a
    24-hour window. Storing the date means the comparison cannot drift with the
    zone's own offset changes -- and British Columbia stopped falling back in
    2026-03-08 (task 112 C.10's tzdata finding), so a 24-hour window and a day
    agree today and would not have before.
    """
    value = (state.get("raised") or {}).get(ident)
    return str(value) if isinstance(value, str) else ""


def spent_today(state: Mapping[str, Any], ident: str, *, now: float,
                tz: str = DEFAULT_TZ) -> bool:
    """Has this item had its turn today, by either route?

    Design 3.5's rule, ported from `ivp:56`: "an item raised and not taken up is
    not raised again the same day". BOTH routes spend the day — the robot saying
    it, and the decision engine declining it — because the rule is about the
    item's turn and not about the outcome.

    **RENAMED FROM `declined_today` BY TASK 213, BECAUSE ITS NAME WENT FALSE THE
    MOMENT THE RULE GOT ITS SECOND WRITER.** Until then `mark_raised` had exactly
    one caller, `Decider._drop`, so every entry in the map WAS a decline and the
    old name was accurate. 213 item 1 added the missing caller on the speech
    path — the one the rule was always about, since ivp:56 says *raised* — and a
    predicate named `declined_today` then returned True for an item the robot had
    just said out loud. The map was never a decline map; it only had a decline
    writer.

    "Was it raised or was it declined" is a different question and is answered
    from the LEDGER (`agenda.raised` against `agenda.declined`), not from here. A
    second map would have made two mechanisms for one rule, which is what
    `decide.py`'s own docstring warns against.
    """
    return raised_day(state, ident) == local_date(now, tz)


def mark_raised(state: dict[str, Any], ident: str, *, now: float,
                tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """Record that this item was raised, with the DAY taken from `now`'s stamp.

    The day comes from the instant of the raise, not from `date.today()`: a test
    that asked the clock would fail for seven hours a day on this box (task 105
    B.7's trap, `tests/contract/test_console_api.py:332`), and a reader comparing
    two days must be comparing two values derived the same way.
    """
    raised = dict(state.get("raised") or {})
    raised[ident] = local_date(now, tz)
    state["raised"] = raised
    #: BRIEF 485 (3): and the instant, which the raise pressure is read from.
    stamps = dict(state.get(RAISED_AT_KEY) or {})
    stamps[ident] = round(float(now), 3)
    state[RAISED_AT_KEY] = stamps
    #: BRIEF 368: THE RAISE IS THE FAMILY'S TOO (485: its `spent_ts` is a
    #: raise pressure on every wording of the subject, by any writer).
    family = family_of_row(state, ident)
    if family:
        spend_family_day(state, family, now=now, tz=tz)
    return state


# -------------------------------------------------------------- the best moment


def moment_matches(item: Item, moment: str | None) -> bool:
    """Does this opening suit this item?

    `MOMENT_ANY` takes any opening and an item never matches NO opening: raising
    something needs a moment, and "whenever" is still an opening's worth of
    permission. An unknown moment string matches only an `any` item, which is the
    fail-closed direction -- a moment nobody has registered is not an invitation.
    """
    if not moment:
        return False
    if item.best_moment == MOMENT_ANY:
        return True
    return item.best_moment == moment


def met_curiosity(item: Item) -> str:
    """BRIEF 716 (b): the curiosity a raise of this item puts to him, so his
    reply can close it: its `store_key`, else a family that is a curiosity's
    key (a `connect` that met a curiosity is filed under it, `attention.
    connect_item`). "" for neither. Pure."""
    key = str(item.store_key or "")
    if key.startswith("curiosity."):
        return key
    family = str(item.family or "")
    return family if family.startswith("curiosity.") else key


def key_for(item: Item) -> str:
    """The cooling table's key for one item. ONE SPELLER, three readers.

    The item's own `topic_key` when the producing faculty minted one (loom and
    reverie, from the curiosity's `question`), and otherwise the hash of the
    SUBJECT -- which for becoming, intentions, rituals and the spool is already
    the words, so hashing it is hashing the topic. "" when neither yields
    tokens, and every reader treats "" as "this want has no topic identity" and
    leaves it uncooled rather than sharing one key with every other such want.
    """
    return str(item.topic_key or "") or cooling.topic_key(item.subject)


def cooling_factor(state: Mapping[str, Any], row: Mapping[str, Any], *,
                   now: float) -> float:
    """One agenda row's cooling multiplier now. 1.0 when nothing cools it.

    **AN OBLIGATION IS NEVER COOLED** (brief 310 step 6, pinned either way). A
    must-by is a promise: `due` already exempts it from the same-day rule and
    the design prices it at 30 to clear any availability short of a hard gate.
    "He did not answer, so he does not care" is not a safe reading of a promise
    -- he may not have heard it -- and the one mechanism that could bring a
    cooled want back is the value this would be scaling down.
    """
    item = from_row(row)
    #: BRIEF 380: nor a reaction, which carries something to say about what
    #: he just did and lives two minutes -- a subject he let pass yesterday
    #: is no reason to say nothing about what he did now.
    if item is None or item.obligation or is_reaction(item):
        return 1.0
    return cooling.factor(state, key_for(item), now=now)


#: BRIEF 375: THE REFUSAL REASONS `due` APPLIES, one spelling each, which
#: `mind_say` counts on `/health.mind.say.passed_over`. A family's reason is
#: `FAMILY_PREFIX` plus `family_blocked`'s word (`cooling`,
#: `taken_up`).
DUE_SUPERSEDED = "superseded"
DUE_EXPIRED = "expired"
DUE_MOMENT = "moment"
DUE_ABSENT = "absent"
#: BRIEF 485 (3): was "raised today" (and the family's "today"): the last
#: raise's pressure is over the item's want. A reaction said is "said".
DUE_RAISE_PRESSURE = "raise pressure"
DUE_SAID = "said"
#: BRIEF 486: a condition supersede's pressure is over the item's want.
DUE_CONDITION_PRESSURE = "condition pressure"
DUE_FAMILY_PREFIX = "family "
#: And the two `raisable_now` adds: a want the cooling scales below one, and a
#: `topic` item whose topic is not worked now.
DUE_COOLED = "cooled"
DUE_UNWORKED = "unworked topic"
#: **BRIEF 697 A (5): ONE ENTRY PER RECORD AT THE DECIDER.** A curiosity
#: record worked into a topic and still open on the asked route was offered
#: as two items at once, a `topic` item and a `curiosity` one, both naming it
#: by `store_key` (664: 19 records). Both stay on the list as they were made;
#: `due` shows the decider the one that wants it most (`record_rank`) and
#: refuses the other with this reason, while that one is due itself.
DUE_SAME_RECORD = "same record"
#: `mind.pursuit.ORIGIN`, spelled here because `pursuit` imports this module.
ASKED_ORIGIN = "curiosity"
RECORD_ORIGINS: tuple[str, ...] = ("topic", ASKED_ORIGIN)


def record_rank(state: Mapping[str, Any], row: Mapping[str, Any], *,
                now: float) -> tuple[float, int, float, str]:
    """BRIEF 697 A (5): which of one record's items the decider is shown: the
    higher want (`by_want`'s value times cooling), then the asked route, then
    the older, then the id, so exactly one wins. Pure."""
    item = from_row(row)
    want = float(item.value) * cooling_factor(state, row, now=now) if item else 0.0
    return (round(want, 9), 1 if str(row.get("origin") or "") == ASKED_ORIGIN else 0,
            -as_float(row.get("created_ts")), str(row.get("id") or ""))


def same_record(state: Mapping[str, Any], row: Mapping[str, Any]) -> list[dict[str, Any]]:
    """BRIEF 697 A (5): the OTHER items on the list naming this row's record
    (`store_key`), of the two origins that offer one record twice. Pure."""
    if str(row.get("origin") or "") not in RECORD_ORIGINS:
        return []
    key = str(row.get("store_key") or "")
    if not key:
        return []
    ident = str(row.get("id") or "")
    return [dict(o) for o in (state.get("items") or ())
            if isinstance(o, Mapping) and o is not row
            and str(o.get("origin") or "") in RECORD_ORIGINS
            and str(o.get("store_key") or "") == key
            and str(o.get("id") or "") != ident]


def due_refusal(state: Mapping[str, Any], row: Mapping[str, Any], *, now: float,
                moment: str | None, present: Sequence[str] = (),
                tz: str = DEFAULT_TZ, one_per_record: bool = True) -> str:
    """Why `due` leaves this row out at this opening, or "" when it is due.

    BRIEF 375: `due`'s own test, row by row, so a reader that needs the REASON
    (`raisable_now`, `/health.mind.say.passed_over`) reads the one test and
    not a copy of it. BRIEF 697 A (5): last, an item another item on its
    record outranks, that one due itself, is `DUE_SAME_RECORD`
    (`one_per_record` False is the test without it, for the rival).
    """
    #: BRIEF 373: A RAW ITEM IS NEVER DUE, superseded or not, whatever its
    #: age -- only a worked `topic` item brings a curiosity up.
    if is_raw(row):
        return DUE_SUPERSEDED
    #: BRIEF 392: a ritual item refused on its condition rests before it is
    #: offered again (and re-checked again). BRIEF 486: by pressure, not an hour.
    if row.get(SUPERSEDED_FIELD) == SUPERSEDED_CONDITION and \
            condition_pressure(row, now=now) > item_want(state, row, now=now):
        return DUE_CONDITION_PRESSURE
    item = from_row(row)
    created = as_float(row.get("created_ts"))
    if item is None or not created or aged_out(item, created, now):
        return DUE_EXPIRED
    #: BRIEF 668: A THING SEEN ONLY BY THE SCENE LINE IS NOT ASKED ABOUT
    #: until a close look saw it (`sighting.DUE_UNLOOKED`); one a look showed
    #: to be something else is a misreading (`sighting.DUE_MISREAD`).
    unlooked = sighting.refusal(state, row)
    if unlooked:
        return unlooked
    #: BRIEF 711: A PASSING MOMENT IS LET GO AT ABOUT A DAY (`worth.faded`):
    #: not due, still a row, still a thought. BRIEF 723: a moment of his body
    #: at an hour (`worth.fade_reason`).
    if worth.faded(row, now=now):
        return worth.fade_reason(row)
    #: BRIEF 887: grounded only in the talk in progress (a), met (b), or
    #: pointing at a thing it does not carry (c) -- not submitted.
    held = talk_items.refusal(state, row)
    if held:
        return held
    if not moment_matches(item, moment):
        return DUE_MOMENT
    if item.target is not None and item.target not in tuple(present):
        return DUE_ABSENT
    ident = str(row.get("id") or item.ident())
    #: BRIEF 382: AN IMMEDIATE REACTION IS AN OBLIGATION AND STILL SAID ONCE.
    #: A promise re-offered is the promise; a reaction re-said is nagging.
    if is_reaction(item) and was_raised(state, ident):
        return DUE_SAID
    #: BRIEF 485 (3): THE LAST RAISE'S PRESSURE, the item's or its family's,
    #: against the item's want; continuous, no day. An obligation pays none.
    if not item.obligation and \
            raise_pressure(state, row, now=now) > item_want(state, row, now=now):
        return DUE_RAISE_PRESSURE
    #: BRIEF 368: THE FAMILY'S REFUSAL -- cooling after a raise he did not
    #: take up, or done for 14 days after one he did.
    if not item.obligation:
        held = family_blocked(state, row, now=now, tz=tz)
        if held:
            return DUE_FAMILY_PREFIX + held
    if one_per_record:
        rivals = same_record(state, row)
        if rivals:
            mine = record_rank(state, row, now=now)
            for other in rivals:
                if record_rank(state, other, now=now) > mine and not due_refusal(
                        state, other, now=now, moment=moment, present=present, tz=tz,
                        one_per_record=False):
                    return DUE_SAME_RECORD
    return ""


def due(state: Mapping[str, Any], *, now: float, moment: str | None,
        present: Sequence[str] = (), tz: str = DEFAULT_TZ) -> list[dict[str, Any]]:
    """The items this opening could raise, the most valuable first.

    Four refusals, and each is a rule from design 3.5 rather than a filter chosen
    here: expired (the shelf life), the wrong moment (best-moment matching), its
    person is not here (an item about somebody is not raised to the room), and
    the last raise's pressure over its want (BRIEF 485 (3); was the same-day
    decline). An OBLIGATION pays no raise pressure -- a promise re-offered is
    not nagging, it is the promise -- but not the others. The test is `due_refusal`'s (BRIEF 375).
    """
    out: list[dict[str, Any]] = []
    for row in state.get("items") or ():
        if due_refusal(state, row, now=now, moment=moment, present=present, tz=tz):
            continue
        #: TASK 310: **THE COOLING SCALES THE ORDER, NOT ONLY THE BID.** A
        #: cooled want that still sorted first would reach the gate ahead of a
        #: warm one and spend the opening on itself, and the gate would then
        #: refuse it on a value it was no longer offering. One multiplier, read
        #: through `cooling_factor`, used here and in `to_candidate` -- the two
        #: readers the module's header names.
        out.append(dict(row))
    return by_want(state, out, now=now)


def by_want(state: Mapping[str, Any], rows: Sequence[Mapping[str, Any]], *,
            now: float) -> list[dict[str, Any]]:
    """`rows`, the highest want first: `due`'s order, for every reader of the list.

    Value descending, and an OBLIGATION ahead of everything at equal value:
    design 3.5 gives it "value enough to clear any availability short of a hard
    gate", and ordering is where that is honoured when two items tie. BRIEF
    589: the list itself is kept in the order its items were made and is cut
    by no count, so a reader that shows only some of it takes them from here.
    """
    out: list[tuple[float, dict[str, Any]]] = []
    for row in rows:
        item = from_row(row)
        if item is None:
            continue
        out.append((float(item.value) * cooling_factor(state, row, now=now), dict(row)))
    out.sort(key=lambda pair: (pair[0], 1.0 if pair[1].get("must_by") else 0.0),
             reverse=True)
    return [row for _value, row in out]


def raisable_now(state: Mapping[str, Any], *, now: float, present: Sequence[str] = (),
                 tz: str = DEFAULT_TZ,
                 topic_worked: Callable[[str], bool] | None = None,
                 ) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """BRIEF 375: the items that could IN FACT be raised now, and the rest by reason.

    `due` at each of `RAISE_MOMENTS` (the raiser's own reader, so never a
    superseded item or a held-down family), then two more refusals the gate
    applies by price rather than by rule: a COOLED want (`cooling_factor`
    below one: the gate bids on a fraction of it and its pressure is dropped
    every tick) and a `topic` item whose topic is not worked now
    (`topic_worked(store_key)` false; with no `topic_worked`, every topic
    item counts as worked). An obligation is never cooled and is never set
    aside here. Returns `(rows, {reason: count})`, the rows in `due`'s order.
    """
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for moment in RAISE_MOMENTS:
        for row in due(state, now=now, moment=moment, present=present, tz=tz):
            ident = str(row.get("id"))
            if ident not in seen:
                seen.add(ident)
                rows.append(row)
    passed: dict[str, int] = {}

    def set_aside(reason: str) -> None:
        passed[reason] = passed.get(reason, 0) + 1

    for row in state.get("items") or ():
        if str(row.get("id")) in seen:
            continue
        reasons = [due_refusal(state, row, now=now, moment=m, present=present, tz=tz)
                   for m in RAISE_MOMENTS]
        set_aside(next((r for r in reasons if r and r != DUE_MOMENT), DUE_MOMENT))
    out: list[dict[str, Any]] = []
    for row in rows:
        item = from_row(row)
        if item is not None and not item.obligation and \
                cooling_factor(state, row, now=now) < 1.0:
            set_aside(DUE_COOLED)
            continue
        if item is not None and item.origin == TOPIC_ORIGIN and topic_worked is not None \
                and not topic_worked(str(item.store_key or item.subject)):
            set_aside(DUE_UNWORKED)
            continue
        out.append(row)
    return out, passed


def motive_gain(item: Item, gains: Mapping[str, float] | None) -> float:
    """BRIEF 325: this item's learned multiplier, or 1.0. The two exemptions.

    **AN OBLIGATION IS UNTOUCHED AT 30** -- `cooling_factor`'s rule restated for
    the gain, and the same sentence: a must-by is a promise, the design prices
    promises and not faculties, and "he did not answer, so he does not care" is
    not a safe reading of a promise he may not have heard.

    **AND A SELF-PRICED ITEM IS UNTOUCHED**, because a faculty that priced its
    own item has already made the claim this number exists to adjust. Scaling it
    would be learning about an origin from an item that did not take the origin's
    price, and the origin's own items would then be the only evidence about a
    number two kinds of item are spending.
    """
    if item.obligation or self_priced(item):
        return 1.0
    from . import motive_gains

    return motive_gains.gain_for(gains, item.origin)


def self_priced(item: Item) -> bool:
    """Did the PRODUCING FACULTY name a price of its own, rather than take the table's?

    **IT IS NOT `value_asked is not None`, AND THAT NEARLY SHIPPED AS THE WHOLE
    OF BRIEF 325.** `from_row` sets `value_asked=as_float(row.get("value"), 0.0)
    or None` on EVERY stored row -- it has to, because the row is the item's one
    record and the field is where the number lands coming back -- so on the
    `to_candidate` path, which is the only path a candidate is ever built on,
    `value_asked` is never None. A gain exempted on that test would have exempted
    every item in production, turned 3.8 off entirely, and left an `item(...,
    value_asked=40.0)` arm passing for the wrong reason while the feature did
    nothing: the by-construction pass this phase has now found five times.
    No live faculty passes `value_asked` at creation at all (measured: the four
    callers are all in `tests/`).

    So the question the brief is asking -- "did a faculty price this itself" -- is
    answered by COMPARING the number on the row with the origin's table entry,
    which is the only thing that can answer it. An item carrying exactly
    `VALUE_BY_ORIGIN[origin]` (or `DEFAULT_VALUE` for an origin not in the table)
    took the table's price and is re-priced; anything else named its own and is
    not. The comparison is on a float that `as_row` rounded to 4 places, so it is
    an epsilon and never `==`.
    """
    if item.value_asked is None:
        return False
    table = VALUE_BY_ORIGIN.get(item.origin, DEFAULT_VALUE)
    return abs(float(item.value_asked) - float(table)) > 1e-6


def to_candidate(row: Mapping[str, Any], *, now: float,
                 cooling_mult: float = 1.0,
                 gains: Mapping[str, float] | None = None,
                 worth_of: Mapping[str, Any] | None = None,
                 yield_of: Mapping[str, Any] | None = None,
                 prices: Mapping[str, float] | None = None) -> Candidate | None:
    """An agenda row as a candidate for the moment's gate. The one crossing.

    The shelf life is CLAMPED to what remains of the item's own, and then to the
    queue's TTL, because `Candidate` refuses anything longer (`candidates.py`'s
    `__post_init__`: a candidate that outlives the queue is unreachable). The item
    keeps its own longer life in the store -- the clamp is about this attempt, not
    about the intention.

    **BRIEF 325: `gains` IS AN ARGUMENT AND NOT A LOOKUP.** This module has no
    store handle in `due` or `to_candidate` -- the same constraint `store_key` and
    `topic_key` are fields for -- so the caller reads `state.mind.motive_gains`
    ONCE A TICK and hands the mapping in. `None` and `{}` both mean "every gain
    reads 1.0", which is also what the knob off means, so there is no second
    branch here for the knob.
    """
    item = from_row(row)
    created = as_float(row.get("created_ts"))
    #: BRIEF 373: the second reader refuses a raw item as `due` does.
    if item is None or not created or is_raw(item):
        return None
    #: BRIEF 505 (3): an item kept until told has no shelf to run out.
    remaining = QUEUE_TTL_S if item.until_told else created + item.shelf - now
    if remaining <= 0.0:
        return None
    #: BRIEF 726: A ROW ON THE CAMERA ALONE THAT PASSED NEITHER DOOR (it joins
    #: no held line; it is not unusual here) is no candidate for speech. The
    #: item stays on the agenda and its record stays a thought: nothing is
    #: deleted, only not offered to the gate. BRIEF 726b: for EVERY origin,
    #: camera-only read from the item's grounds (`worth.camera_of`, stamped
    #: at first touch and read again at the collect); an agenda candidate is
    #: words (rung 4), so a look or the antennas are not refused here.
    if worth.shut(worth_of):
        return None
    gain = motive_gain(item, gains)
    #: BRIEF 740: THE TICK'S PRICE SETTINGS (`mind.prices`, read once a tick
    #: by the caller as the gains are; None is every default).
    base, price_terms = priced(item, row, prices)
    return Candidate(
        source="agenda",
        target=item.target,
        #: TASK 310: scaled by the topic's cooling, which the CALLER reads off
        #: the agenda state and hands in. It is a parameter and not a second
        #: state read because this function takes a ROW and not the state, and
        #: `agenda.cooling_factor(state, row)` is the one speller of it --
        #: `moment.py`'s `_agenda_candidates` calls them in that order so the
        #: value the gate bids on is the value `due` ordered by.
        #:
        #: BRIEF 325: AND SCALED BY THE ORIGIN'S MOTIVE GAIN, which `due` does
        #: NOT apply -- deliberately, and it is the one asymmetry with the
        #: cooling above. `due`'s multiplier decides which items are OFFERED and
        #: in what order within one tick; the gain decides what an offered want
        #: is WORTH at the gate. Putting the gain in the order as well would let
        #: a learned 0.6 push an origin's item down the order and out of
        #: sight (a view's cut, the prompt's `say.AGENDA_SHOWN`), so the origin
        #: would stop being raised, stop collecting outcomes, and keep the gain
        #: that silenced it for ever -- a feedback loop with no way back.
        #: Bounded at [0.6, 1.4] it cannot reorder section 7's spread
        #: (reverie at 1.4 is 5.6; intention at 0.6 is 7.2).
        #: BRIEF 711: AND SCALED BY ITS WORTH (`worth.factor`: a passing
        #: moment's shelf, the joins score, the kind's standing), read by the
        #: caller once a tick as the cooling is. 698b's affect multiplies this
        #: same value after, at the gate's price.
        #: BRIEF 712: AND BY ITS RECORD'S RECENT YIELD (`recent_yield.of_item`:
        #: a record whose passes find nothing fades to a quarter, one new
        #: finding restores it), read once a tick as the worth is. Same value,
        #: same product: cooling x gain x worth (711) x yield (712); 698b's
        #: affect multiplies after, at the gate's price.
        value=base * max(0.0, float(cooling_mult)) * gain
        * (float(worth_of["product"]) if worth_of else 1.0)
        * (float(yield_of["product"]) if yield_of else 1.0),
        lowest_rung=RUNG_OBLIGATION if item.obligation else RUNG_RAISE,
        shelf_life_s=min(remaining, QUEUE_TTL_S),
        obligation=item.obligation,
        #: BRIEF 325: the gain already spent in `value`, named beside it so a
        #: census of the held queue can tell the learned part from the asked
        #: part. 1.0 for an obligation and for a self-priced item, which is the
        #: reading `motive_gain` returns and not a missing one.
        gain=gain,
        why=item.why or item.origin,
        #: TASK 158 D3: THE SUBJECT AND ORIGIN TRAVEL AS THEIR OWN KEYS, because
        #: the decision engine's D3 state is "the agenda item's subject and origin
        #: (ours, not his)" and neither is recoverable at the act site otherwise.
        #:
        #: NOT by parsing `agenda_id`. `ident()` is `origin:target:subject` and its
        #: own docstring says "Nothing ever PARSES this back apart" -- a target may
        #: contain a colon (`id:Ryan` does), so a split on `:` silently mangles
        #: every targeted item. And `why` carries the origin only when the item
        #: stated no reason of its own (`item.why or item.origin` above), so
        #: reading origin off `why` is right exactly when the item said least.
        #:
        #: They are OURS, which is why they may go in a decision's state at all:
        #: the subject is the faculty's own word for what it wants to raise and the
        #: origin is which faculty wanted it. Neither is Ryan's speech. A `target`
        #: IS his roster key and is deliberately NOT added here -- the state is
        #: about the want, not about who it is aimed at, and `who` already travels
        #: separately for the one consumer that needs it.
        #: TASK 219 step 1: `store_key` RIDES HERE BESIDE THEM, for the same
        #: reason and under the same rule. It is ours and not his -- the
        #: faculty's own `state` key for its own row -- and it is what the act
        #: site resolves the note from, so without it `perform` would have to
        #: re-read the agenda and be the second reader of the item.
        #:
        #: It is a JOIN KEY AND NEVER A STRING TO SPEAK. Nothing downstream
        #: formats it into a prompt; `words_frame` reads it only as present or
        #: absent and quotes the RESOLVED note, which is the fault 213 shipped
        #: (the key reached the model as the thing the robot meant to say).
        meta={"agenda_id": str(row.get("id") or item.ident()),
              "subject": item.subject, "origin": item.origin,
              "store_key": item.store_key,
              #: BRIEF 380: the bound event, for the act's cause. Only when
              #: bound, so no other origin's candidate changes shape.
              **({"event_id": item.event_id, "event_text": item.event_text}
                 if item.event_id else {}),
              #: BRIEF 382: which threshold made it immediate, for the cause.
              **({"immediate": item.immediate,
                  "immediate_match": item.immediate_match}
                 if item.immediate else {}),
              #: BRIEF 711: its worth, only on an item that stands on a curiosity.
              **({"worth": dict(worth_of)} if worth_of else {}),
              #: BRIEF 712: its record's recent yield, only on a worked record.
              **({"yield": dict(yield_of)} if yield_of else {}),
              #: BRIEF 730 (3): a private follow-up's flag, only when flagged.
              **({PRIVATE_FIELD: item.private} if item.private else {}),
              #: BRIEF 740: what the tick's settings did to its price, only
              #: when they did something.
              **({"price": price_terms} if price_terms else {})},
    )


# ------------------------------------------------------------ BRIEF 368: families


def family_for(store: Any, item: Item | None) -> str:
    """The item's subject family: 369's topic key, or "" for none.

    THE RULE FOR EVERY ORIGIN, stated once. An item that draws on a curiosity
    -- a `topic` item, a loom or reverie arm left on the agenda by a pre-369
    build, any writer whose `store_key` is a `curiosity.*` key, or one that
    names its topic in `family` (a research goal's finished offer) -- takes
    THAT ROW'S key, followed through `merged_into` to the topic that holds it,
    so every writer on one topic shares one family. An origin with no topic
    key (intention, ritual, becoming, expectation, relief, deliberation, a
    make or remember goal's offer) has NO family and keeps its per-item
    identity exactly as before 368: its own same-day mark and 310's factor.
    AN OBLIGATION HAS NO FAMILY: a must-by is exempt, as it is from 310.
    """
    if item is None or item.obligation:
        return ""
    key = str(item.family or "")
    if not key and str(item.store_key or "").startswith("curiosity."):
        key = str(item.store_key)
    if not key:
        return ""
    try:
        from . import topics

        return topics.follow(store, key)[:STORE_KEY_CHARS]
    except Exception:  # noqa: BLE001 - an unreadable pointer is the key itself
        log.warning("agenda: the family pointer could not be followed", exc_info=True)
        return key[:STORE_KEY_CHARS]


def stamp_families(store: Any, state: dict[str, Any]) -> int:
    """Key every item row that has no family yet. FIRST TOUCH; NOTHING DELETED.

    A row written before 368 (or offered by a writer that named none) carries
    no `family` field; this resolves it once and writes it on the row -- ""
    for a want with no topic -- so the lookup is never made twice. Returns
    how many rows it keyed.
    """
    keyed = 0
    rows = [dict(r) for r in (state.get("items") or ())]
    for row in rows:
        if FAMILY_FIELD in row:
            continue
        row[FAMILY_FIELD] = family_for(store, from_row(row))
        keyed += 1
    if keyed:
        state["items"] = rows
    return keyed


def _families(state: Mapping[str, Any]) -> dict[str, Any]:
    table = state.get(FAMILIES_KEY)
    return dict(table) if isinstance(table, Mapping) else {}


def family_row(state: Mapping[str, Any], family: str) -> dict[str, Any]:
    got = _families(state).get(str(family or ""))
    return dict(got) if isinstance(got, Mapping) else {}


def _put_family(state: dict[str, Any], family: str, row: Mapping[str, Any]) -> None:
    table = _families(state)
    table[str(family)] = dict(row)
    if len(table) > FAMILIES_CAP:
        oldest = sorted(table, key=lambda k: as_float((table[k] or {}).get("raised_ts")))
        for key in oldest[:len(table) - FAMILIES_CAP]:
            table.pop(key, None)
    state[FAMILIES_KEY] = table


def family_of_row(state: Mapping[str, Any], ident: str) -> str:
    """The family stamped on the item row `ident`, or ""."""
    for row in state.get("items") or ():
        if str(row.get("id")) == str(ident):
            return str(row.get(FAMILY_FIELD) or "")
    return ""


def spend_family_day(state: dict[str, Any], family: str, *, now: float,
                     tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """THE FAMILY'S TURN: the day (a record) and, BRIEF 485 (3), the instant
    its raise pressure is read from (`spent_ts`)."""
    row = family_row(state, family)
    row["day"] = local_date(now, tz)
    row["spent_ts"] = round(float(now), 3)
    row.setdefault("step", 0)
    row.setdefault("state", FAMILY_RAISED)
    _put_family(state, family, row)
    return row


def note_family_raise(state: dict[str, Any], family: str, *, now: float,
                      tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """A raise IN WORDS: the stamp a later cooling or take-up is judged from."""
    row = spend_family_day(state, family, now=now, tz=tz)
    row["raised_ts"] = round(float(now), 3)
    row["raises"] = as_int(row.get("raises")) + 1
    _put_family(state, family, row)
    return row


def family_cool(state: dict[str, Any], family: str, *, raised_ts: float,
                rebuffed: bool = False) -> dict[str, Any] | None:
    """A raise in words he did NOT take up: the next step, 1, 2, 4, 8, 14 days.

    Measured from the raise's own stamp. A raise he took up (by either
    reading, in any order) is not cooled: the take-up wins. BRIEF 654 (3):
    except a reply that did not take the subject (`rebuffed`,
    `cooling.declined`), which is a rebuff and cools it whatever else read it.
    """
    row = family_row(state, family)
    taken = row.get("taken_up_ts")
    if not rebuffed and taken is not None and as_float(taken) >= float(raised_ts):
        return None
    step = as_int(row.get("step")) + 1
    days = COOL_STEPS_DAYS[min(step, len(COOL_STEPS_DAYS)) - 1]
    #: BRIEF 486: `until` is when the step's pressure clears a plain want.
    weight = COOL_WEIGHTS[min(step, len(COOL_WEIGHTS)) - 1]
    row.update(step=step, state=FAMILY_COOLING, days=days,
               cooled_ts=round(float(raised_ts), 3),
               until=round(pressure_clears_at(float(raised_ts), weight=weight,
                                              half_life=FAMILY_HL_S, want=1.0), 3))
    _put_family(state, family, row)
    return row


def family_take_up(state: dict[str, Any], family: str, *, raised_ts: float,
                   at: float) -> dict[str, Any] | None:
    """A raise in words he TOOK UP: done for 14 days, the cooling steps reset."""
    row = family_row(state, family)
    taken = row.get("taken_up_ts")
    if taken is not None and as_float(taken) >= float(raised_ts):
        return None
    row.update(step=0, state=FAMILY_TAKEN_UP, days=TAKEN_UP_DAYS,
               taken_up_ts=round(float(at), 3), reopened_by=None,
               until=round(pressure_clears_at(float(at), weight=TAKEN_UP_W,
                                              half_life=FAMILY_HL_S, want=1.0), 3))
    _put_family(state, family, row)
    return row


def take_up(store: Any, ident: str, *, at: float) -> dict[str, Any] | None:
    """BRIEF 368: 355's take-up of a SPOKEN raise, on the item's family.

    Called from `last_bid.take_up_run` for a spoken rung only: a raise that
    was never spoken (a want-less glance whose window his turn fell in) is
    not a take-up, and nothing calls this for one. Returns the family row,
    or None when there was nothing to take up. Never raises.
    """
    try:
        state = load(store)
        stamp_families(store, state)
        family = family_of_row(state, ident)
        if not family:
            return None
        raised = as_float(family_row(state, family).get("raised_ts"), float(at))
        row = family_take_up(state, family, raised_ts=raised, at=at)
        if row is None or not save(store, state):
            return None
        _log_family(store, EVENT_TAKEN_UP, family, row, now=at)
        return row
    except Exception:  # noqa: BLE001 - the take-up never costs the turn
        log.warning("agenda: the family take-up was not written", exc_info=True)
        return None


def family_pressure(state: Mapping[str, Any], family: str, *, now: float) -> float:
    """BRIEF 486: what a family's cooling or take-up leaves on its items now
    (was a refusal until `until`). 0.0 for a family raised, re-opened or
    unknown. PURE."""
    fam = family_row(state, family)
    kind = fam.get("state")
    if kind == FAMILY_COOLING:
        step = max(1, as_int(fam.get("step")))
        #: the raise the step was measured from (`cooled_ts`, BRIEF 486), or
        #: the family's last raise for a row written before it
        at = as_float(fam.get("cooled_ts")) or as_float(fam.get("raised_ts"))
        return pressure(at or None, now=now,
                        weight=COOL_WEIGHTS[min(step, len(COOL_WEIGHTS)) - 1],
                        half_life=FAMILY_HL_S)
    if kind == FAMILY_TAKEN_UP:
        return pressure(as_float(fam.get("taken_up_ts")) or None, now=now,
                        weight=TAKEN_UP_W, half_life=FAMILY_HL_S)
    return 0.0


def family_blocked(state: Mapping[str, Any], row: Mapping[str, Any], *,
                   now: float, tz: str = DEFAULT_TZ) -> str:
    """Why this item's family keeps it down now, or "" when it does not.

    `cooling` (a step after a raise not taken up) or `taken_up` (14 days
    after one that was). A family re-opened by new work, or whose time has
    run out, is due again. BRIEF 485 (3): its raise today is no longer a
    refusal here; it is `raise_pressure` in `due_refusal`.
    """
    family = str(row.get(FAMILY_FIELD) or "")
    #: BRIEF 380: a reaction is exempt from the family hold, as from 310.
    if not family or is_reaction(row):
        return ""
    fam = family_row(state, family)
    if not fam:
        return ""
    del tz
    #: BRIEF 486: the family's pressure against this item's want (a bare
    #: family row, as `/health` asks, is read at a plain want of 1.0).
    want = item_want(state, row, now=now) if from_row(row) is not None else 1.0
    if fam.get("state") in (FAMILY_COOLING, FAMILY_TAKEN_UP) and \
            family_pressure(state, family, now=now) > want:
        return str(fam.get("state"))
    return ""


def reopen_families(store: Any, state: dict[str, Any], *, now: float) -> list[str]:
    """A TAKEN-UP family with a NEW PIECE OF WORK since the take-up is due again.

    The piece is 369's (`topics.note_work`, state `work`): a re-derivation
    adds none, so it re-opens nothing. The family row NAMES the piece that
    re-opened it (`reopened_by`: its kind, pass and stamp).
    """
    out: list[str] = []
    for family, fam in _families(state).items():
        if not isinstance(fam, Mapping) or fam.get("state") != FAMILY_TAKEN_UP:
            continue
        if float(now) >= as_float(fam.get("until")):
            continue
        since = as_float(fam.get("taken_up_ts"))
        piece = _new_work(store, family, since=since)
        if piece is None:
            continue
        row = dict(fam)
        row.update(state=FAMILY_REOPENED, until=round(float(now), 3),
                   reopened_by=piece)
        _put_family(state, family, row)
        _log_family(store, EVENT_REOPENED, family, row, now=now)
        out.append(family)
    return out


def _new_work(store: Any, family: str, *, since: float) -> dict[str, Any] | None:
    try:
        from . import residents, topics

        row = residents._raw(store, topics.follow(store, family)) or {}
    except Exception:  # noqa: BLE001 - an unreadable topic re-opens nothing
        return None
    for piece in reversed(list(row.get(topics.WORK_FIELD) or ())):
        if isinstance(piece, Mapping) and as_float(piece.get("ts")) > since:
            return {"kind": str(piece.get("kind") or ""),
                    "pass": str(piece.get("pass") or ""),
                    "ts": round(as_float(piece.get("ts")), 3)}
    return None


def apply_settled(state: dict[str, Any], settled: Sequence[Mapping[str, Any]], *,
                  now: float) -> list[tuple[str, dict[str, Any]]]:
    """310's settled checks, on their families: silence steps, a reply takes up.

    Both readings are of a raise IN WORDS (310 arms a check only on one), so
    neither can take a never-spoken item up.
    """
    out: list[tuple[str, dict[str, Any]]] = []
    for check in settled:
        family = str(check.get("family") or "")
        if not family:
            continue
        raised = as_float(check.get("raised_ts"), float(now))
        if check.get("event") == cooling.EVENT_ANSWERED and not check.get("declined"):
            row = family_take_up(state, family, raised_ts=raised, at=raised)
            event = EVENT_TAKEN_UP
        else:
            #: BRIEF 654 (3): a reply that would not take the subject cools
            #: its family as a raise he let pass does. BRIEF 716 (b): and a
            #: confession he heard (told), whatever he said back.
            row = family_cool(state, family, raised_ts=raised,
                              rebuffed=bool(check.get("declined") or check.get("told")))
            event = EVENT_STEPPED
        if row is not None:
            out.append((event, {FAMILY_FIELD: family, **row}))
    return out


#: BRIEF 716 (d): one row per record his words closed, with his words and
#: the line they answered, for the Wanting page.
EVENT_CLOSED_BY_HIM = "agenda.closed_by_him"
CLOSED_NOT_HIS = "not his"
CLOSED_TOLD = "told"
#: BRIEF 716 (b): one row per open item cooled as a rebuked line's neighbour.
EVENT_NEIGHBOUR_COOLED = "agenda.neighbour_cooled"
VIA_WORDS = "words"
VIA_MEANING = "meaning"


def closed_by_him(store: Any, check: Mapping[str, Any], *, key: str, how: str,
                  now: float) -> None:
    """BRIEF 716 (d): the record his words closed, his words and its line.
    Never raises."""
    try:
        append_ledger(store, LEDGER_SOURCE, {
            "event": EVENT_CLOSED_BY_HIM, "key": str(key)[:STORE_KEY_CHARS], "how": how,
            "his_words": str(check.get("reply_text") or "")[:cooling.LINE_CHARS],
            "reply_turn": as_int(check.get("reply_turn")),
            "line": str(check.get("line_text") or "")[:cooling.LINE_CHARS],
            "line_turn": as_int(check.get("line_turn")), "at": round(float(now), 3)},
            writer=WRITER)
    except Exception:  # noqa: BLE001 - the record never costs the close
        log.warning("agenda: the closed-by-him row was not written", exc_info=True)


def cool_neighbours(store: Any, state: dict[str, Any],
                    settled: Sequence[Mapping[str, Any]], *, now: float) -> int:
    """**BRIEF 716 (b): A REBUKE COOLS WHAT IS NEAR WHAT IT REBUKED.** For each
    settled raise he refused (`declined`) or heard confessed (`told`), every
    OTHER open item whose own line is on the raised line's subject -- by the
    one words matcher (`subject.match_words`, the store's lexicon) or in
    meaning (`subject.meaning_ids`: the meaning tick found the line near the
    item at `subject.MEANING_BAR`) -- has its family cooled by the family
    weights (`family_cool`, rebuffed) and its cooling key halved, whatever
    record, family or label it is filed under. One `agenda.neighbour_cooled`
    row each. Returns how many. Never raises."""
    from . import subject
    from .common import read_state

    rebuked = [c for c in settled if (c.get("declined") or c.get("told"))
               and str(c.get("line_text") or "").strip()]
    if not rebuked:
        return 0
    try:
        lexicon = subject.lexicon(store)
        meaning = read_state(store, subject.MEANING_STATE)
        stamp_families(store, state)
    except Exception:  # noqa: BLE001 - an unread lexicon cools by meaning only
        log.warning("agenda: the neighbours' lexicon could not be read", exc_info=True)
        lexicon, meaning = subject.EMPTY, None
    cooled = 0
    for check in rebuked:
        said = subject.words(check.get("line_text"))
        line_turn = as_int(check.get("line_turn"))
        own = str(check.get("family") or "")
        for row in list(state.get("items") or ()):
            if not isinstance(row, Mapping):
                continue
            ident = str(row.get("id") or "")
            family = family_of_row(state, ident) or str(row.get(FAMILY_FIELD) or "")
            item = from_row(row)
            if item is None or item.obligation or (own and family == own):
                continue
            via = ""
            if line_turn and line_turn in subject.meaning_ids(meaning, ref_for(ident)):
                via = VIA_MEANING
            elif said:
                offer = subject.union(*(subject.words(t)
                                        for t in subject.offer_texts(store, row) if t))
                if offer and subject.match_words(said, offer, lexicon):
                    via = VIA_WORDS
            if not via:
                continue
            if family:
                family_cool(state, family, raised_ts=as_float(check.get("raised_ts"), now),
                            rebuffed=True)
            cooling.cool(state, key_for(item), now=now)
            cooled += 1
            try:
                append_ledger(store, LEDGER_SOURCE, {
                    "event": EVENT_NEIGHBOUR_COOLED, "agenda_ref": ref_for(ident),
                    "family": family[:STORE_KEY_CHARS], "via": via, "line_turn": line_turn,
                    "at": round(float(now), 3)}, writer=WRITER)
            except Exception:  # noqa: BLE001
                log.warning("agenda: the neighbour row was not written", exc_info=True)
    return cooled


def resolve_asked(store: Any, settled: Sequence[Mapping[str, Any]], *,
                  now: float) -> int:
    """BRIEF 440: A QUESTION HE ANSWERS CLOSES. Returns how many closed.

    A settled check whose raise named a curiosity by its key, answered by his
    reply (`cooling.reply`: his channels or room speech, BRIEF 571) inside
    `cooling.ASKED_WINDOW_S`, resolves that row with
    his words as the answer, `resolve_via: asked` and the turn as provenance
    (`turn:<id>`); not frivolous, because he answered. A row already closed is
    left alone. Logged per row; never raises: the record never costs the collect.

    **BRIEF 725 (C2): ONLY WHAT THE LINE ASKED.** 11-29/30: four raises named
    one row while their lines asked another ("which coastal animal is the
    best one?" under a row about the transcriber's names), and his replies to
    those lines closed the named rows. The line's booking (`mind.voiced`,
    written by the answer judgement on his next turn) says which rows it
    voiced:

    * BOOKED: his words were judged against what the line asked, with that
      row always shown (`brain.mind_loop.curiosity_answers`), so the answer
      is the judgement's and nothing is resolved here; a denial closes the
      row only when the line voiced it.
    * NOT BOOKED (his reply was room speech, which no judgement reads, or no
      judgement ran): as before 725, the raise's named row. The words
      matcher was tried here and refused true raises ("What's over there on
      your right?" shares one word with its row), so a line is read for what
      it asked by meaning, in the judgement, or not at all.

    **(C4)** A loom, reverie or preoccupation row the line voiced is
    answerable like any question, by the judgement; unbooked, an arm he
    replied to is still taken up (368), not answered.
    """
    from . import curiosity, residents, voiced

    closed = 0
    for check in settled:
        asked = check.get("asked")
        if not isinstance(asked, Mapping) or not asked.get("curiosity"):
            continue
        key = str(asked["curiosity"])
        turn_id = as_int(asked.get("turn_id"))
        try:
            row = curiosity._raw_row(store, key)
            if row is None or not curiosity.is_open(row) or turn_id <= 0:
                continue
            if asked.get("told"):
                #: BRIEF 716 (b): ITS OWN ERROR, HEARD ONCE: told, not asked.
                #: Closed by his hearing it, no answer and no fact kept.
                if curiosity.told(store, key,
                                  line_turn=as_int(asked.get("line_turn")) or turn_id,
                                  reply_turn=as_int(check.get("reply_turn")), now=now):
                    closed_by_him(store, check, key=key, how=CLOSED_TOLD, now=now)
                    log.info("agenda: curiosity %s closed as told (turn %s)", key, turn_id)
                continue
            #: BRIEF 827 (2): THE ITEM'S LINE ASKED HIM SOMETHING AND HE
            #: ANSWERED. Whatever row the booking says the question voiced (a
            #: DETAIL's ask is matched to another row, or to none), the item
            #: it was raised from is not offered again until new work lands
            #: on its record (`curiosity.ask_answered`). Not an answer to the
            #: record's own question: nothing is resolved here for it.
            #: BRIEF 828: NOT A "WHAT?". A reply that asks again or answers
            #: nothing (`cooling.non_answer`, own_line's one test) marks
            #: nothing: the item stays under its ordinary pressure.
            if (voiced.questions_in(check.get("line_text"))
                    and not asked.get("declined")
                    and not cooling.non_answer(asked.get("text"))):
                curiosity.put_and_answered(store, key,
                                           line_turn=as_int(check.get("line_turn")),
                                           reply_turn=turn_id, now=now)
            line = voiced.entry(store, str(check.get("line_run") or ""))
            booking = voiced.booked(line)
            if booking is not None and key not in voiced.voiced_keys(line):
                log.info("agenda: curiosity %s was named by the raise but its line did "
                         "not ask it; nothing closed (turn %s)", key, turn_id)
                continue
            if asked.get("declined"):
                #: BRIEF 654 (3): HE DID NOT RECOGNISE IT OR WOULD NOT TAKE IT.
                #: Nothing is answered and no fact is his; the record is
                #: closed as not his to answer and never raised again.
                if curiosity.decline(store, key, turn_id=turn_id, now=now):
                    closed_by_him(store, check, key=key, how=CLOSED_NOT_HIS, now=now)
                    log.info("agenda: curiosity %s closed as not his to answer "
                             "(turn %s)", key, turn_id)
                continue
            if booking is not None:
                #: The judgement read his words against what the line asked,
                #: an arm the line voiced included (C4).
                continue
            if residents.is_arm(key, row):
                #: Unbooked, nothing says the line ASKED the arm: a loom or
                #: reverie topic he replied to is taken up (368), not answered.
                continue
            out = curiosity.resolve(store, key, str(asked.get("text") or ""), now=now,
                                    via="asked", source=f"turn:{turn_id}")
        except Exception:  # noqa: BLE001 - one answer never costs the collect
            log.warning("agenda: curiosity %s was not resolved by turn %s", key,
                        turn_id, exc_info=True)
            continue
        if out.get("ok"):
            closed += 1
            log.info("agenda: curiosity %s resolved by his turn %s (asked)", key, turn_id)
    return closed


def declined_subjects(store: Any, text: Any, *, at: float) -> list[dict[str, Any]]:
    """BRIEF 654 (3): the records a raise put to him that this turn of his
    (`text`, at `at`) did not recognise or would not take: each pending
    check whose reply window holds `at` and whose raise stood on a curiosity
    (its `curiosity`, else its family). [] when the words are not a denial
    (`cooling.declined`) or no raise was waiting on him. Never raises."""
    if not cooling.declined(text):
        return []
    out: list[dict[str, Any]] = []
    try:
        row = read_state(store, STATE)
        pending = cooling._pending(row) if isinstance(row, Mapping) else []
        for check in pending:
            start = as_float(check.get("raised_ts"))
            end = as_float(check.get("due_ts"))
            if not start <= float(at) <= end:
                continue
            key = str(check.get("curiosity") or "")
            if not key:
                family = str(check.get("family") or "")
                key = family if family.startswith("curiosity.") else ""
            got = store.get("state", key) if key else None
            body = got.get("json") if isinstance(got, Mapping) else None
            if isinstance(body, Mapping):
                out.append({"key": key, **body})
    except Exception:  # noqa: BLE001 - an unread raise refuses nothing
        log.warning("agenda: the raise his turn declined could not be read", exc_info=True)
    return out


def goal_heard(store: Any, settled: Sequence[Mapping[str, Any]]) -> int:
    """BRIEF 441: A GOAL HEARS HIS ANSWER. Returns how many replies were written.

    The settled check whose raise named a goal, answered by his `voice`/`web`
    turn inside `cooling.ASKED_WINDOW_S` (440's join), appends `he said: <his
    words>` with the turn id to that goal's `log` (`goals.heard`), at the
    reply's own instant. No progress. Never raises: the record never costs
    the collect.
    """
    from . import goals

    wrote = 0
    for check in settled:
        asked = check.get("asked")
        if not isinstance(asked, Mapping) or not asked.get("goal"):
            continue
        try:
            row = goals.heard(store, str(asked["goal"]), asked.get("text"),
                              turn=as_int(asked.get("turn_id")),
                              at=as_float(asked.get("at")))
        except Exception:  # noqa: BLE001 - one reply never costs the collect
            log.warning("agenda: goal %s did not hear turn %s", asked.get("goal"),
                        asked.get("turn_id"), exc_info=True)
            continue
        wrote += int(row is not None)
    return wrote


def log_suppressed(store: Any, state: dict[str, Any], *, now: float,
                   tz: str = DEFAULT_TZ) -> int:
    """`agenda.cooled` WITH ITS FAMILY, ONCE PER FAMILY PER DAY, never per tick.

    For every item its family is holding down; the family row keeps the day
    it was last logged, so the ten-minute collect writes one row a day.
    """
    today = local_date(now, tz)
    held: dict[str, int] = {}
    for row in state.get("items") or ():
        item = from_row(row)
        if item is None or item.obligation:
            continue
        why = family_blocked(state, row, now=now, tz=tz)
        if why:
            family = str(row.get(FAMILY_FIELD))
            held[family] = held.get(family, 0) + 1
    logged = 0
    for family, n in held.items():
        fam = family_row(state, family)
        if fam.get("logged_day") == today:
            continue
        fam["logged_day"] = today
        _put_family(state, family, fam)
        _log_family(store, cooling.EVENT_COOLED, family, fam, now=now, suppressed=n,
                    why=family_blocked(state, {FAMILY_FIELD: family}, now=now, tz=tz))
        logged += 1
    return logged


def _log_family(store: Any, event: str, family: str, row: Mapping[str, Any], *,
                now: float, suppressed: int | None = None, why: str = "") -> None:
    out: dict[str, Any] = {"event": event, FAMILY_FIELD: str(family)[:STORE_KEY_CHARS],
                           "state": str(row.get("state") or ""),
                           "step": as_int(row.get("step")),
                           "at": round(float(now), 3)}
    if row.get("until") is not None:
        out["until"] = iso(as_float(row.get("until")))
    if suppressed is not None:
        out["suppressed"] = int(suppressed)
    if why:
        out["why"] = why
    if row.get("reopened_by"):
        out["reopened_by"] = dict(row["reopened_by"])
    try:
        append_ledger(store, LEDGER_SOURCE, out, writer=WRITER)
    except Exception:  # noqa: BLE001 - the record never costs the agenda
        log.warning("agenda: the %s row was not written", event, exc_info=True)


#: `/health.mind.agenda`'s keys, in one place, so the reader and its test agree.
HEALTH_KEYS = ("items", "families", "superseded")
FAMILY_HEALTH_FIELDS = ("family", "state", "step", "until")


def health(store: Any, *, now: float, tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """`/health.mind.agenda`: the item count and every family held down NOW,
    with its state, step and next-eligible time. One state read; no scan."""
    state = load(store, now=now)
    families = []
    for family, fam in sorted(_families(state).items(),
                              key=lambda kv: as_float((kv[1] or {}).get("until"))):
        why = family_blocked(state, {FAMILY_FIELD: family}, now=now, tz=tz)
        if not why or not isinstance(fam, Mapping):
            continue
        until = as_float(fam.get("until"))
        families.append({"family": family, "state": why, "step": as_int(fam.get("step")),
                         "until": iso(until) if until > float(now) else None})
    #: BRIEF 373 (3): the raw items kept in state and marked superseded.
    superseded = sum(1 for r in state.get("items") or ()
                     if isinstance(r, Mapping) and r.get(SUPERSEDED_FIELD))
    return {"items": count(state), "families": families, "superseded": superseded}


def raised_recently(store: Any, *, now: float,
                    days: float = float(COOL_STEPS_DAYS[-1])) -> list[dict[str, str]]:
    """BRIEF 368 (amendment 17:03Z): the families raised in words in the last
    14 days, as `{family, state, question}` -- what a reflective pass is shown
    so it does not re-derive a subject he has already been told."""
    state = load(store)
    out: list[dict[str, str]] = []
    try:
        from . import residents, topics
    except Exception:  # noqa: BLE001 - pragma: no cover
        return out
    for family, fam in sorted(_families(state).items(),
                              key=lambda kv: -as_float((kv[1] or {}).get("raised_ts"))):
        if not isinstance(fam, Mapping) or fam.get("raised_ts") is None:
            continue
        if float(now) - as_float(fam.get("raised_ts")) > days * DAY_S:
            continue
        row = residents._raw(store, topics.follow(store, family)) or {}
        question = str(row.get("question") or row.get("text") or "").strip()
        if not question:
            continue
        taken = fam.get("state") in (FAMILY_TAKEN_UP, FAMILY_REOPENED)
        out.append({FAMILY_FIELD: family,
                    "state": FAMILY_TAKEN_UP if taken else "not_taken_up",
                    "question": question})
    return out


#: The block's lines, spelled once for the three passes that carry it.
RAISED_HEAD = ("Subjects you have already raised with him in the last 14 days. "
               "Thinking one of these again is not new; only a genuinely new "
               "development on it is worth writing:")
RAISED_LINE = {"not_taken_up": "- already raised, not taken up: {q}",
               FAMILY_TAKEN_UP: "- taken up: {q}"}
RAISED_LIMIT = 6
RAISED_CHARS = 160


def raised_block(store: Any, *, now: float) -> str:
    """The prompt block, or "" when nothing was raised (the frame is then
    byte for byte what it was before 368). Never raises."""
    try:
        got = raised_recently(store, now=now)[:RAISED_LIMIT]
    except Exception:  # noqa: BLE001 - a missing block never costs the pass
        log.warning("agenda: the raised block was not built", exc_info=True)
        return ""
    if not got:
        return ""
    from .common import truncate

    lines = [RAISED_LINE[g["state"]].format(q=truncate(g["question"], RAISED_CHARS))
             for g in got]
    return "\n".join([RAISED_HEAD, *lines])


# ------------------------------------------------------------------ the writers


#: The lifecycle events. NOT in `TRIGGERS`-style tables anywhere: these are
#: records of what happened to an item, not things that can be chosen.
EVENT_CREATED = "agenda.created"
#: **`agenda.raised` MEANS THE ROBOT RAISED IT, and until task 213 it did not.**
#: Its only writer was `Decider._drop`, on the DECLINE path, so a lifecycle read
#: of created / raised / expired had the middle term backwards and a count of it
#: would have been published as "how often the robot raised a want" when it meant
#: the opposite. The writer is now the site that PERFORMS the speech
#: (`social/perform.py`), and the decline keeps its own event below.
EVENT_RAISED = "agenda.raised"
#: TASK 213: the decline, named for what it is. `Decider._drop` spends the item's
#: turn for the day (`mark_raised` is the right primitive for that: its map is a
#: spent marker and `person_pressure` reads its stamp, 485) and that is
#: a real event worth a row -- it was only ever the NAME that was wrong.
EVENT_DECLINED = "agenda.declined"
EVENT_EXPIRED = "agenda.expired"
#: BRIEF 368: a family's three transitions besides `agenda.cooled` (310's
#: event name, which the suppressed-item row reuses with its `family`).
EVENT_STEPPED = "agenda.family_cooled"
EVENT_TAKEN_UP = "agenda.taken_up"
EVENT_REOPENED = "agenda.reopened"
#: BRIEF 373: a raw item kept in state and marked superseded by its topic.
EVENT_SUPERSEDED = "agenda.superseded"


def log_lifecycle(store: Any, event: str, *, ident: str, origin: str = "",
                  best_moment: str = "", shelf_s: float | None = None,
                  now: float | None = None, topic: str = "", reason: str = "",
                  kept: str = "") -> None:
    """One ledger row for an item's create, raise or expiry. Never the subject.

    BRIEF 967: `reason` is why a close was made (`NO_NOTE_WHY`,
    `DUPLICATE_WHY`), and `kept` the `agenda_ref` of the item a duplicate
    gave way to; both are left off when empty, so every other row is as it was.

    **WHY THE AGENDA NEEDED THIS (197 step 3).** An item lived only in
    `state.mind.agenda`, which `collect` overwrites every ten minutes, so after
    it expired NOTHING recorded that it had existed, been raised or been
    dropped: 189's keep could be shown to have fired and never shown to have
    MATTERED. That is 195's fault at the agenda -- a state row keyed by name
    has no history -- and the repair is the same one.

    **THE REF, NOT THE ID.** `Item.ident()` is `origin:target:slug(subject)[:48]`
    and is READABLE ENGLISH -- it IS the subject, up to 48 characters, by its
    own docstring. So the row carries `ref_for(ident)`: `REF_CHARS` of its
    sha256, fixed length, no content. That helper is `candidates.ref_for`,
    imported rather than re-spelled, because two hashes of one id is how a
    join silently stops matching. It is the same construct the social row's
    `agenda_ref` has carried since 2026-10-13, and it is resolvable against
    this store's own agenda state, which legitimately holds the subject.

    `origin`, `best_moment` and the shelf are closed vocabularies and numbers,
    so they travel as themselves: they are what a reader of the series needs to
    ask whether a kept IDEA ever reached an opening.

    Never raises: accounting does not cost the agenda a write.
    """
    ref = ref_for(ident)
    if not ref:
        return
    row: dict[str, Any] = {"event": event, "agenda_ref": ref}
    if origin:
        row["origin"] = origin
    if best_moment:
        row["best_moment"] = best_moment
    if shelf_s is not None:
        row["shelf_life_s"] = round(float(shelf_s), 1)
    #: BRIEF 369 (5): A TOPIC'S ROW NAMES ITS TOPIC, so a read can walk a raised
    #: item's history back through its `topic.work` rows. The key is the
    #: curiosity row's own (`curiosity.<...>`).
    if topic:
        row["topic"] = str(topic)[:STORE_KEY_CHARS]
    if reason:
        row["reason"] = str(reason)
    if kept:
        row["kept"] = str(kept)
    if now is not None:
        row["at"] = round(float(now), 3)
        row["ts"] = iso(now)
    try:
        append_ledger(store, LEDGER_SOURCE, row, writer=WRITER)
    except Exception:  # noqa: BLE001 - the record never costs the write
        log.warning("agenda: the %s row was not written", event, exc_info=True)


#: BRIEF 803: the idents the last collect refused for resting on a turn of
#: his that was cut off, so each refusal's row is written once while it stays
#: refused (replaced at every collect: what is offered now, not a history).
FRAGMENT_REFUSED_KEY = "fragment_refused"


def item_grounds(store: Any, item: Item, *, now: float) -> list[Any]:
    """BRIEF 803/825: an offered item's grounds as the frame reads them
    (`telling.all_grounds`), and a connection's own `why`. Raises on a read
    that fails (each caller decides)."""
    from . import telling

    decision = {"origin": item.origin, "store_key": item.store_key,
                "candidate_why": item.why, "event_text": item.event_text}
    refs: list[Any] = [telling.all_grounds(store, decision, now=now)]
    if item.origin == "connect":
        refs.append(item.why)
    return refs


#: BRIEF 825: the idents the last collect refused as a doubt about what was
#: heard; each refusal's row is
#: written once while it stays refused (as `FRAGMENT_REFUSED_KEY`).
HEARING_REFUSED_KEY = "hearing_refused"


def item_asks(store: Any, item: Item) -> list[str]:
    """BRIEF 825: what the item would ask or say: its subject and event text,
    and the question and line of the row it stands on. Never raises."""
    words = [item.subject, item.event_text or ""]
    try:
        got = store.get("state", item.store_key) if item.store_key else None
        row = got.get("json") if isinstance(got, Mapping) else None
    except Exception:  # noqa: BLE001
        row = None
    if isinstance(row, Mapping):
        words.extend(str(row.get(f) or "") for f in ("question", "to_him", "thought"))
    return [w for w in words if w]


def on_hearing(store: Any, item: Item, *, was: set[str] | frozenset[str] = frozenset(),
               now: float, refs: Any = None) -> str:
    """BRIEF 825: is this offered item a doubt about what was heard
    (`hearing_doubt`)? The reason, "" when it stands. The refusal's row is
    written unless the ident was refused at the last collect. Never raises."""
    from . import fragment, hearing

    try:
        refs = item_grounds(store, item, now=now) if refs is None else refs
        found = hearing.judge(store, text=item_asks(store, item), refs=refs)
    except Exception:  # noqa: BLE001
        log.warning("agenda: the item's hearing was not judged", exc_info=True)
        return ""
    if found is None:
        return ""
    if item.ident() not in was:
        hearing.refuse(store, site=fragment.SITE_AGENDA, reason=found[0], turns=found[1],
                       now=now, key=item.store_key or item.ident(), writer=WRITER)
    return found[0]


def on_fragment(store: Any, item: Item, *, was: set[str] | frozenset[str] = frozenset(),
                now: float, refs: Any = None) -> bool:
    """BRIEF 803: does this offered item rest on a turn of his that was cut
    off or incomplete (`mind.fragment`)? Its grounds as the frame reads them
    (`telling.all_grounds`: his turns, a curiosity's cites and details with
    their sources, a follow-up's quotes), and its own `why` (a connection's
    `event t<id> met ...`). The refusal's row is written unless the ident
    was refused at the last collect. Never raises: a ground that cannot be
    judged is not refused."""
    from . import fragment

    try:
        refs = item_grounds(store, item, now=now) if refs is None else refs
        cut = fragment.cut_ground(store, refs)
    except Exception:  # noqa: BLE001
        log.warning("agenda: the item's grounds were not judged", exc_info=True)
        return False
    if cut is None:
        return False
    if item.ident() not in was:
        fragment.refuse(store, site=fragment.SITE_AGENDA, turn_id=cut[0], how=cut[1],
                        now=now, key=item.store_key or item.ident(), writer=WRITER)
    return True


#: **BRIEF 808: THE COLLECT'S ONE CACHE.** What a collect reads whole is
#: read once into one dict for that collect (807's look cache, now held by
#: `collect` itself): the pages and facts of the look, and the open curiosity
#: rows `topics` and `pursuit` each read (`curiosity.open_rows(cache=)`). A
#: faculty's `agenda_items(store, now=, tz=)` signature is every faculty's,
#: so the cache reaches it as the collect's context, set only while a
#: faculty's items are being collected; outside a collect it is None and
#: every read is the read it always was.
_COLLECT_CACHE: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar(
    "agenda_collect_cache", default=None)


def collect_cache() -> dict[str, Any] | None:
    """BRIEF 808: the running collect's cache, or None outside a collect."""
    return _COLLECT_CACHE.get()


def _unmetered(name: str) -> contextlib.AbstractContextManager[Any]:
    return contextlib.nullcontext()


def writer_name(writer: Any) -> str:
    """BRIEF 807: a faculty's name on the job row (`mind.rituals` -> `rituals`)."""
    return str(getattr(writer, "__name__", None) or type(writer).__name__).rsplit(".", 1)[-1]


#: BRIEF 967 (c): the `reason` on an `agenda.expired` row for an item closed
#: because its note did not resolve, and (b) for a folded page's telling whose
#: keeper holds its own item.
NO_NOTE_WHY = "no_note"
DUPLICATE_WHY = "duplicate"


def close_unresolved(store: Any, state: dict[str, Any], *, now: float) -> dict[str, int]:
    """BRIEF 967: AN ITEM WHOSE NOTE DOES NOT RESOLVE IS NEVER SUBMITTED.

    Live, 12-04 to 12-11: 61 of 61 `NO_WANT_FRAME` words calls ("I have no
    particular thing noted to say") were for a REAL agenda item whose key
    resolved to "" at the act (`residents.note_for_key`), and none was
    spoken. Here, at the collect, every keyed item (`store_key`) is read by
    that one resolver, and one that reads "" is taken off the agenda with an
    `agenda.expired` row, `reason: no_note`: the want is not kept, so it is
    never a frame with nothing in it. `NO_WANT_FRAME` stays for an urge that
    truly has no item.

    (b) A telling keyed by a FOLDED page (`position.gta6` after gta6 ->
    gta-vi) resolves through its keeper (`position.keeper_of`); when the
    keeper holds its own item, the folded one is closed as a duplicate
    (`reason: duplicate`, `kept`: the keeper item's ref).

    A raw item 373 superseded is a record, never due, and is left alone; an
    item with no key quotes its subject and is not read. A resolver that
    raises keeps its item: an unread note is not proof of none. Returns the
    counts by reason. Never raises."""
    from . import position, residents

    out = {NO_NOTE_WHY: 0, DUPLICATE_WHY: 0}
    rows = [r for r in (state.get("items") or ()) if isinstance(r, Mapping)]
    keyed = {str(r.get("store_key") or ""): r for r in rows if r.get("store_key")}
    try:
        tell = position._tell_load(store)
    except Exception:  # noqa: BLE001 - no fold read, no duplicate closed
        log.warning("agenda: the tellings' folds could not be read", exc_info=True)
        tell = {}
    gone: list[tuple[Mapping[str, Any], str, str]] = []
    for r in rows:
        key = str(r.get("store_key") or "")
        if not key or r.get(SUPERSEDED_FIELD):
            continue
        if key.startswith(position.TELL_PREFIX) and tell:
            pid = key.removeprefix(position.TELL_PREFIX)
            keeper = position.keeper_of(tell, pid)
            mine = keyed.get(f"{position.TELL_PREFIX}{keeper}")
            if keeper != pid and mine is not None and mine is not r:
                gone.append((r, DUPLICATE_WHY, ref_for(str(mine.get("id") or ""))))
                continue
        try:
            note = residents.note_for_key(store, key)
        except Exception:  # noqa: BLE001 - an unread note keeps its item
            log.warning("agenda: the note of %s could not be read", key, exc_info=True)
            continue
        if not str(note or "").strip():
            gone.append((r, NO_NOTE_WHY, ""))
    if not gone:
        return out
    closing = {id(r) for r, _w, _k in gone}
    state["items"] = [r for r in (state.get("items") or ()) if id(r) not in closing]
    for r, why, kept in gone:
        out[why] += 1
        log_lifecycle(store, EVENT_EXPIRED, ident=str(r.get("id") or ""),
                      origin=str(r.get("origin") or ""), now=now,
                      topic=str(r.get("store_key") or ""), reason=why, kept=kept)
    return out


def collect(store: Any, *, now: float, writers: Sequence[Any] = (),
            tz: str = DEFAULT_TZ,
            stage: Callable[[str], contextlib.AbstractContextManager[Any]] | None = None,
            ) -> dict[str, Any]:
    """Ask every faculty for its items, sweep, and save. Returns a count row.

    The faculties are PASSED IN rather than imported, so this module does not
    import five others to call one function on each -- and so a test drives the
    collection with a stub that cannot be mistaken for a faculty's real answer.
    `brain`'s mind loop is what hands it the real five.

    BRIEF 807: `stage(name)` is entered around each stage of the collect (each
    faculty by its `writer_name`, and the collect's own passes), so the caller
    can put each one's seconds and rows read on the job's row. `mind/` only
    names the stages; what is measured is `brain`'s.

    BRIEF 812: the collect's one cache (808's) holds its row memo
    (`common.row_memo_for`) for the whole collect: a ledger or fact row read
    by its id is read once a collect, and none is kept past it.
    """
    #: BRIEF 808: one cache for the collect, the faculties' and the look's.
    cache: dict[str, Any] = {}
    with row_memo_for(cache):
        return _collect(store, now=now, writers=writers, tz=tz, stage=stage, cache=cache)


def _collect(store: Any, *, now: float, writers: Sequence[Any], tz: str,
             stage: Callable[[str], contextlib.AbstractContextManager[Any]] | None,
             cache: dict[str, Any]) -> dict[str, Any]:
    stage = stage if stage is not None else _unmetered
    with stage("load"):
        state = load(store, now=now)
    #: **TASK 310 step 3: THE RESPONSE WATCHER RUNS HERE, FIRST.**
    #:
    #: Before the sweep, because a check settles against the item that was
    #: raised and the sweep may be the tick that drops it; and here rather than
    #: on a timer of its own, because this is the one job that already runs on
    #: a cadence (ten minutes, 285 rows in 309's 48 h window, mean gap 606.3 s)
    #: and a want's 180 s window closing is not worth a second scheduler entry.
    #: THE COST IS THE LAG: a window that closes at 12:01 is judged at the next
    #: collect and not at 12:04. The judgement is over a CLOSED interval read
    #: off the rows' own stamps, so the lag changes no outcome -- only when the
    #: ledger row is written.
    #:
    #: BRIEF 571: whose turn answers a raise is `cooling.reply`'s one rule
    #: (his channels and room speech inside the window, never the robot's own
    #: rows), not a pair handed in from `brain/`.
    with stage("settle"):
        settled = cooling.settle(store, state, now=now, ledger_source=LEDGER_SOURCE)
    #: THE IDENTS BEFORE THE SWEEP, so `created` means created and not
    #: re-offered: `add` is a keyed UPSERT, and a faculty that offers the same
    #: want every tick would otherwise write a creation row every ten minutes.
    before = {str(r.get("id")) for r in (state.get("items") or ())}
    #: TASK 213 item 4: THE ORIGIN IS CAPTURED BEFORE THE SWEEP, because `sweep`
    #: returns idents and the item is gone by the time the row is written. Until
    #: this, `agenda.expired` carried `ident` and `now` only, so the series could
    #: not say WHICH FACULTY'S want timed out -- the one question its own
    #: docstring says it exists for (189's keep "could be shown to have fired and
    #: never shown to have MATTERED"). Measured by gx10-1 on its first real read:
    #: `origin` NULL on all ten rows.
    #:
    #: Not read back off the ident. `Item.ident()` is `origin:target:slug(subject)`
    #: and its own docstring says "Nothing ever PARSES this back apart"; a target
    #: may contain a colon (`id:Ryan` does), so a split would mangle every
    #: targeted item -- the same reason 158 D3 threads subject and origin as their
    #: own keys instead of parsing `agenda_id`.
    origins = {str(r.get("id")): str(r.get("origin") or "")
               for r in (state.get("items") or ())}
    #: BRIEF 368: the settled checks move their families, and a taken-up
    #: family with new work on its topic is re-opened.
    with stage("settled"):
        for event, fam in apply_settled(state, settled, now=now):
            _log_family(store, event, str(fam.get(FAMILY_FIELD)), fam, now=now)
        #: BRIEF 716 (b): a rebuke or a heard confession cools its neighbours.
        cool_neighbours(store, state, settled, now=now)
        resolve_asked(store, settled, now=now)
        #: BRIEF 711 (c): his response moves the standing of the raise's KIND.
        worth.learn(store, settled, now=now)
    with stage("worth"):
        #: BRIEF 711: and each curiosity an item stands on carries its kind.
        worth.stamp_records(store, state)
        #: BRIEF 726b: an item read camera-only is read by its grounds again.
        worth.restamp_camera(store, state)
    with stage("reopen"):
        goal_heard(store, settled)
        reopen_families(store, state, now=now)
    with stage("sweep"):
        dropped = sweep(state, now=now, tz=tz)
        for ident in dropped:
            log_lifecycle(store, EVENT_EXPIRED, ident=str(ident),
                          origin=origins.get(str(ident), ""), now=now)
    added = 0
    failed = 0
    refused = 0
    #: BRIEF 803: the idents refused at the last collect for resting on a cut
    #: turn, and this collect's.
    was_cut = {str(i) for i in (state.get(FRAGMENT_REFUSED_KEY) or ())}
    cut_now: list[str] = []
    #: BRIEF 825: and those refused as a doubt about what was heard.
    was_heard = {str(i) for i in (state.get(HEARING_REFUSED_KEY) or ())}
    heard_now: list[str] = []
    for writer in writers:
        items_for = getattr(writer, "agenda_items", None)
        if items_for is None:
            continue
        held = _COLLECT_CACHE.set(cache)
        try:
            with stage(writer_name(writer)) as line, reach.keep_tally() as kept:
                try:
                    offered = list(items_for(store, now=now, tz=tz) or ())
                finally:
                    #: BRIEF 823: a faculty that read `reach.context` has the
                    #: keep's counts on its line (`keep_hit`, `keep_made`).
                    if isinstance(line, dict) and kept.touched():
                        line.update(kept.fields())
        except Exception:  # noqa: BLE001 - one faculty never stops the agenda
            failed += 1
            continue
        finally:
            _COLLECT_CACHE.reset(held)
        with stage("add"):
            for item in offered:
                #: BRIEF 373: A RAW ORIGIN IS NOT A WRITER. An Item of origin loom,
                #: reverie or inner_life offered here is refused, and a writer that
                #: reopens 369's closed path is logged once per collect below.
                if isinstance(item, Item) and is_raw(item):
                    refused += 1
                    continue
                if isinstance(item, Item):
                    ident = item.ident()
                    #: BRIEF 803: AN ITEM WHOSE GROUNDS HOLD A TURN OF HIS THAT
                    #: WAS CUT OFF IS NOT ADDED. Its refusal row is written once
                    #: per ident while it stays refused (`FRAGMENT_REFUSED_KEY`).
                    try:
                        grounds = item_grounds(store, item, now=now)
                    except Exception:  # noqa: BLE001 - each judge then reads its own
                        grounds = None
                    if on_fragment(store, item, was=was_cut, now=now, refs=grounds):
                        cut_now.append(ident)
                        continue
                    #: BRIEF 825: AN ITEM THAT IS A DOUBT ABOUT WHAT WAS HEARD
                    #: IS NOT ADDED.
                    if on_hearing(store, item, was=was_heard, now=now, refs=grounds):
                        heard_now.append(ident)
                        continue
                    add(state, item, now=now)
                    added += 1
                    if ident not in before:
                        before.add(ident)
                        log_lifecycle(store, EVENT_CREATED, ident=ident,
                                      origin=str(item.origin or ""),
                                      best_moment=str(item.best_moment or ""),
                                      shelf_s=item.shelf, now=now,
                                      topic=topic_of(item))
    if refused:
        log.warning("agenda: %d raw-origin item(s) refused from a writer", refused)
    state[FRAGMENT_REFUSED_KEY] = sorted(set(cut_now))
    state[HEARING_REFUSED_KEY] = sorted(set(heard_now))
    #: BRIEF 967 (c): AN ITEM WHOSE NOTE DOES NOT RESOLVE IS NEVER SUBMITTED.
    with stage("unresolved"):
        close_unresolved(store, state, now=now)
    #: BRIEF 368: first touch keys every new or pre-368 row, and the items a
    #: family holds down are logged once per family per day.
    with stage("families"):
        stamp_families(store, state)
        log_suppressed(store, state, now=now, tz=tz)
    #: BRIEF 742: LOOK BEFORE ASKING, here on the collect's worker thread.
    with stage("look"):
        look_before_asking(store, state, now=now, cache=cache)
    #: BRIEF 921: what he knows of each item, in the same batched way.
    with stage("he_knows"):
        stamp_he_knows(store, state, now=now, cache=cache)
    #: BRIEF 764 (4a, 4b): the door a camera-only item passed, and a cold
    #: ask's price terms, written on its row.
    with stage("door_price"):
        stamp_door_and_price(store, state, now=now)
    with stage("save"):
        save(store, state)
    row = {"event": "agenda_collect", "added": added, "dropped": len(dropped),
           "items": len(state.get("items") or ()), "writers_failed": failed,
           #: TASK 310: the watcher's two counts. `pending` is the one a wiring
           #: fault shows in -- an unsettled check never leaves the list.
           "cooled": sum(1 for r in settled if r.get("event") == cooling.EVENT_COOLED),
           "answered": sum(1 for r in settled if r.get("event") == cooling.EVENT_ANSWERED),
           "pending": len(state.get(cooling.PENDING_KEY) or ())}
    append_ledger(store, LEDGER_SOURCE, row, writer=WRITER)
    return row


#: BRIEF 742: the row fields the look writes (`telling.LOOK_FIELDS`).
KNOWS_FIELD = "knows"
FORM_FIELD = "form"
NEW_FIELD = "knows_new"
LOOK_FIELDS: tuple[str, ...] = (KNOWS_FIELD, FORM_FIELD, NEW_FIELD)
#: The origins whose item may be a question for him (`telling.base_form`).
LOOK_ORIGINS: tuple[str, ...] = ("curiosity", "topic")


def look_before_asking(store: Any, state: dict[str, Any], *, now: float,
                       cache: dict[str, Any] | None = None) -> int:
    """BRIEF 742 (design 3.7): FOR EVERY ITEM WHOSE FORM IS `ask`, what it
    already holds on the subject (`telling.look`) rides on its row as `knows`
    with ref and standing; with a told line its `form` is `tell_ask`, with a
    found one `tell`; and `knows_new` is design 3.4's `new` by the overlap of
    the note with a known line (`reach.new_of`), less the words that name its
    subject (BRIEF 773, `telling.subject_words`), which `priced` multiplies in.
    Run by `collect`, off the voice path; the gate's tick reads only the row.
    PREPARATION NEVER CLOSES A QUESTION: no curiosity row is written. Returns
    how many items were looked at. Never raises."""
    from . import reach, residents, telling
    from . import subject as subj

    cache = cache if cache is not None else {}
    lexicon = None
    n = 0
    for row in state.get("items") or ():
        if not isinstance(row, dict) or str(row.get("origin") or "") not in LOOK_ORIGINS:
            continue
        try:
            decision = worth.decision_of(row)
            form = telling.base_form(store, decision, now=now)
            if form != telling.ASK:
                for name in LOOK_FIELDS:
                    row.pop(name, None)
                continue
            key = str(row.get("store_key") or "")
            record = telling._state(store, key) if key.startswith("curiosity.") else None
            note = residents.note_for_key(store, key) if key else str(row.get("subject") or "")
            if lexicon is None:
                lexicon = subj.lexicon(store)
            found = telling.look(store, record, key=key, note=note, now=now,
                                 lexicon=lexicon, cache=cache)
            #: BRIEF 773: the subject's own name is not what it knows.
            named = telling.subject_words(store, key=key, cache=cache)
            n += 1
        except Exception:  # noqa: BLE001 - one item's look never costs the collect
            log.warning("agenda: the look for %s failed", row.get("id"), exc_info=True)
            continue
        row[KNOWS_FIELD] = [telling.knows_row(g) for g in found]
        row[FORM_FIELD] = telling.form_after(found, telling.ASK)
        row[NEW_FIELD] = round(reach.new_of(reach.Context(now=now), note,
                                            [g.text for g in found], subject=named), 4)
    return n


#: BRIEF 921: what he knows of each item (`telling.HE_KNOWS_FIELD`).
HE_KNOWS_FIELD = "he_knows"


def _about_of(store: Any, row: Mapping[str, Any], note: str) -> str:
    """What an item is about, short: a curiosity's topic, else its subject
    (less a producer's slot word), else its note. Reads through the pass's
    reader."""
    from . import telling

    key = str(row.get("store_key") or "")
    if key.startswith("curiosity."):
        record = telling._state(store, key)
        topic = str((record or {}).get("topic") or "").strip()
        if topic:
            return topic
    subject = str(row.get("subject") or "").strip()
    if subject and subject != "feed story" and not subject.endswith(" view"):
        return subject
    return str(note or subject)


def heard_turns(store: Any) -> list[dict[str, Any]]:
    """BRIEF 921 (rider 2): the live session's turns as `subject.session_turns`
    reads them (its robot lines and his words, newest first, `SCAN`), each
    with its `speech_outcome`, so a line of its own that was never heard is
    not counted as told or talked (`telling.HEARD_OUTCOMES`). ONE query.
    Raises on a store fault."""
    from . import common as _common
    from . import subject as subj
    from . import telling

    marks = ",".join("?" for _ in subj.HIS_SOURCES)
    sup = _common.TURN_SUPERSEDED_BY
    rows = [dict(r) for r in store.read_sql(
        f"SELECT id, ts, role, source, text, {sup}, speech_outcome FROM turns "
        f"WHERE session_id = ? AND (role = ? OR (role = ? AND source IN ({marks}))) "
        "ORDER BY id DESC LIMIT ?",
        (telling.PHRASE_SESSION, subj.ROLE_ROBOT, subj.ROLE_HIS, *subj.HIS_SOURCES,
         subj.SCAN))]
    return [r for r in rows if r["role"] == subj.ROLE_ROBOT or _common.is_his_words(r)]


def stamp_he_knows(store: Any, state: dict[str, Any], *, now: float,
                   cache: dict[str, Any] | None = None) -> int:
    """BRIEF 921: WHAT HE KNOWS OF EACH ITEM, on its row (`he_knows`):
    told him before, talked about with him (with the day of the last), or
    never raised with him (`telling.he_knows_of`). Run by `collect` off the
    voice path, in ONE batched pass: the live session's turns once with
    their speech outcomes (`heard_turns`), the pages once (shared), the rode
    row once, and every item's note and record through `talk_items.OnePass` (906 (b)), so
    the reads do not grow with the items. Returns how many it stamped.
    Never raises."""
    from . import pages, position, residents, talk_items, telling
    from . import subject as subj

    cache = cache if cache is not None else {}
    rows = [r for r in state.get("items") or () if isinstance(r, dict)]
    if not rows:
        return 0
    try:
        turns = heard_turns(store)
        if "pages" not in cache:
            cache["pages"] = pages.pages_one_read(store)
        rode = position.read_rode(store)
        lexicon = subj.lexicon(store)
    except Exception:  # noqa: BLE001 - nothing read stamps nothing
        log.warning("agenda: what he knows could not be read", exc_info=True)
        return 0
    by_id = {str(p.get("id") or ""): p for p in cache["pages"] if isinstance(p, Mapping)}

    def page_of(key: str) -> Mapping[str, Any] | None:
        if key.startswith(position.TELL_PREFIX):
            return by_id.get(key.removeprefix(position.TELL_PREFIX))
        return next((p for p in by_id.values() if key and pages.member(p, key) is not None),
                    None)

    reader = talk_items.OnePass(store)

    def read(row: Mapping[str, Any]) -> tuple[str, str]:
        key = str(row.get("store_key") or "")
        note = residents.note_for_key(reader, key) if key else ""
        return _about_of(reader, row, note), note

    try:
        for _ in range(talk_items.LEARN_PASSES):
            for row in rows:
                read(row)
            if not reader.learn():
                break
    except Exception:  # noqa: BLE001 - what is not learned is read live below
        log.warning("agenda: the notes could not be read together", exc_info=True)
    reader.learning = False
    n = 0
    for row in rows:
        try:
            about, note = read(row)
            row[HE_KNOWS_FIELD] = telling.he_knows_of(
                row, turns=turns, about=about, note=note, lexicon=lexicon,
                page=page_of(str(row.get("store_key") or "")), rode=rode)
            n += 1
        except Exception:  # noqa: BLE001 - one item never costs the collect
            log.warning("agenda: what he knows of %s failed", row.get("id"), exc_info=True)
    return n


#: BRIEF 764 (4a): the door a camera-only item passed (`worth.door_of`):
#: `joins`, `unusual`, or `none` (no candidate). Absent on any other item.
DOOR_FIELD = "ask_door"
DOOR_NONE = "none"
#: BRIEF 764 (4b): a cold ask's price terms: its base, its consequence and the
#: ground and kind that set it. Absent on any other item.
ASK_PRICE_FIELD = "ask_price"


def stamp_door_and_price(store: Any, state: dict[str, Any], *, now: float) -> int:
    """BRIEF 764 (4a, 4b): on each camera-only row the door it passed, and
    on each cold ask its price terms at this collect's settings, so a census
    reads why an item was or was not a candidate and what priced it. Run by
    `collect`, off the voice path. Returns how many rows it stamped. Never
    raises."""
    from . import prices as prices_mod

    try:
        settings = prices_mod.read(store)
        joins = (worth.read(store).get(worth.JOINS_KEY) or {})
    except Exception:  # noqa: BLE001
        log.warning("agenda: the door and price stamps could not be read", exc_info=True)
        return 0
    n = 0
    for row in state.get("items") or ():
        if not isinstance(row, dict):
            continue
        try:
            if row.get(worth.CAMERA_FIELD) is True:
                door, _w = worth.door_of(row, joins.get(worth.joins_key(row)) or {})
                row[DOOR_FIELD] = door or DOOR_NONE
                n += 1
            else:
                row.pop(DOOR_FIELD, None)
            item = from_row(row)
            if item is not None and cold_ask(row) and not self_priced(item):
                value, terms = priced(item, row, settings)
                row[ASK_PRICE_FIELD] = {
                    "base": terms.get("cold_ask"), "consequence": terms.get("consequence"),
                    "ground": str(row.get(worth.GROUND_FIELD) or ""),
                    "kind": str(row.get(worth.KIND_FIELD) or ""),
                    "camera": bool(row.get(worth.CAMERA_FIELD)), "value": round(value, 4)}
                n += 1
            else:
                row.pop(ASK_PRICE_FIELD, None)
        except Exception:  # noqa: BLE001 - one row's stamp never costs the collect
            log.warning("agenda: %s was not stamped", row.get("id"), exc_info=True)
    return n


def knows_new(row: Mapping[str, Any] | None) -> float:
    """BRIEF 742: the `new` term the look left on the row, 1.0 without. PURE."""
    value = as_float((row or {}).get(NEW_FIELD), 1.0)
    return max(0.5, min(1.0, value)) if value else 1.0


def looked_form(row: Mapping[str, Any] | None) -> str:
    """BRIEF 742: the form the look stored on the row, or "". PURE."""
    return str((row or {}).get(FORM_FIELD) or "")


def topic_of(item: Item | None) -> str:
    """BRIEF 369: the topic key a lifecycle row names, or "" for a non-topic item."""
    if item is None or item.origin != TOPIC_ORIGIN:
        return ""
    return str(item.store_key or "")


#: `mind.topics.ORIGIN`, spelled here because `topics` imports this module.
TOPIC_ORIGIN = "topic"


def offer(store: Any, item: Item, *, now: float) -> tuple[str | None, bool]:
    """ONE item onto the agenda, outside `collect`: load, `add`, save, log.

    BRIEF 364: extracted from 354's `Activities._bid` so the two deliberation
    writers (relief's bid and `mind.say`'s want) write through one function
    rather than two copies of four lines. Returns `(agenda_ref, created)`:
    `(None, False)` when the save failed, and `created` False for an upsert of
    an item already on the agenda -- whose lifecycle row is NOT written again,
    `collect`'s own rule ("created means created and not re-offered").
    """
    #: BRIEF 373: the out-of-`collect` writer refuses a raw origin too.
    if is_raw(item):
        return None, False
    state = load(store, now=now)
    before = {str(row.get("id")) for row in (state.get("items") or ())}
    add(state, item, now=now)
    stamp_families(store, state)
    if not save(store, state):
        return None, False
    ident = item.ident()
    created = ident not in before
    if created:
        log_lifecycle(store, EVENT_CREATED, ident=ident, origin=item.origin,
                      best_moment=item.best_moment, shelf_s=item.shelf, now=now)
    return ref_for(ident), created


def count(state: Mapping[str, Any]) -> int:
    return as_int(len(state.get("items") or ()))


__all__ = [
    "CLOSED_NOT_HIS",
    "CLOSED_TOLD",
    "EVENT_CLOSED_BY_HIM",
    "EVENT_NEIGHBOUR_COOLED",
    "closed_by_him",
    "cool_neighbours",
    "met_curiosity",
    "REACTION_KEPT_S",
    "REACTION_ORIGIN",
    "REACTION_SHELF_S",
    "IMMEDIATE_CONVERSATION",
    "IMMEDIATE_KEY",
    "IMMEDIATE_KINDS",
    "IMMEDIATE_STRONG",
    "immediate_today",
    "kept_ahead",
    "is_immediate",
    "is_reaction",
    "COOL_STEPS_DAYS",
    "FAMILIES_KEY",
    "FAMILY_FIELD",
    "EVENT_SUPERSEDED",
    "RAW_ORIGINS",
    "SUPERSEDED_FIELD",
    "is_raw",
    "supersede_raw",
    "TAKEN_UP_DAYS",
    "COOL_WEIGHTS",
    "FAMILY_HL_S",
    "TAKEN_UP_W",
    "family_pressure",
    "family_blocked",
    "family_for",
    "health",
    "raised_block",
    "raised_recently",
    "stamp_families",
    "take_up",
    "DEFAULT_SHELF_LIFE_S",
    "DEFAULT_VALUE",
    "LEDGER_SOURCE",
    "MOMENTS",
    "MOMENT_ACTIVITY_CHANGE",
    "MOMENT_AMBIENT_GATE",
    "MOMENT_ANY",
    "MOMENT_ARRIVAL",
    "MOMENT_ATTENTIVE",
    "MOMENT_NOTICED",
    "MOMENT_PAUSE_AFTER_SPEECH",
    "OBLIGATION_VALUE",
    "OPENING_MOMENTS",
    "MOMENT_QUIET_SETTLED",
    "ORIGINS",
    "RUNG_OBLIGATION",
    "RUNG_RAISE",
    "SHELF_LIFE_S",
    "STATE",
    "STATE_VERSION",
    "SUBJECT_CHARS",
    "VALUE_BY_ORIGIN",
    "motive_gain",
    "self_priced",
    "WRITER",
    "Item",
    "add",
    "collect",
    "cooling_factor",
    "count",
    "drop",
    "key_for",
    "spent_today",
    "due",
    "due_refusal",
    "raisable_now",
    "RAISE_MOMENTS",
    "ASKED_MOMENT_FIELD",
    "EVENT_MOMENT_ANY",
    "raisable_moment",
    "set_unraised_to_any",
    "empty_state",
    "from_row",
    "load",
    "mark_raised",
    "moment_matches",
    "offer",
    "raised_day",
    "by_want",
    "DUE_RAISE_PRESSURE",
    "DUE_SAID",
    "DUE_CONDITION_PRESSURE",
    "CONDITION_HL_S",
    "CONDITION_W",
    "condition_pressure",
    "RAISED_AT_KEY",
    "RAISE_HELD_BY",
    "RAISE_HL_S",
    "RAISE_KEPT_S",
    "RAISE_W",
    "item_want",
    "INVITED_AT_KEY",
    "INVITED_ORIGIN",
    "TAKEN_UP_ORIGIN",
    "AFTERTHOUGHT_ORIGIN",
    "AFTERTHOUGHT_TOPIC_KEY",
    "invited_pick",
    "mark_invited",
    "person_pressure",
    "raise_pressure",
    "raised_at",
    "was_raised",
    "save",
    "sweep",
    "to_candidate",
    "topic_of",
    "TOPIC_ORIGIN",
    "FORM_FIELD",
    "KNOWS_FIELD",
    "LOOK_FIELDS",
    "NEW_FIELD",
    "knows_new",
    "look_before_asking",
    "looked_form",
]
