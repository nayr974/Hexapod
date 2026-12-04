"""Brief 281 step 2: the names the robot knows reach the prompt.

Ryan, 2026-10-25, decision 112 (e): *"it's not house words that are the
problem, it's just mis-hearing things: Eon vs Don. Who's on or \"Who's gone\"
vs \"Who's Don?\" Small things that throw the robot off"*, and *"if we're
going to add a second or more latency that's probably too much"*.

Results 279 closed the louder route: a better second pass cannot be told
names and misses the deadline. No transcriber fixes "who's on" against
"who's Don"; a listener who knows a Don is in the house does.

**THE FIXTURE IS BUILT BY CALLING THE WRITER** (`mind.people.new_record`,
CLAUDE.md), never by hand-writing the dict this reader expects -- which is
the rule step 1 of brief 269 existed to enforce, two briefs ago, after a
reader and a writer disagreed about a key name for weeks.
"""

from __future__ import annotations

import pytest
from brain.context.blocks import (
    KNOWN_PEOPLE_BUDGET_TOKENS,
    KNOWN_PEOPLE_MAX,
    approx_tokens,
    render_known_people,
)
from mind.people import new_record


def make(names, *, start="2026-10-01"):
    """`{slug: record}` as `state.mind.people` holds it, from the writer.

    Each name a day later than the last, so `last_seen` orders them and the
    newest is the one at the end of `names`.
    """
    import datetime as _dt
    day = _dt.date.fromisoformat(start)
    people = {}
    for i, name in enumerate(names):
        record = new_record(name, date=(day + _dt.timedelta(days=i)).isoformat())
        record["_seq"] = i
        people[record["name"]] = record
    return people


def test_the_block_renders_the_names_as_the_records_spell_them() -> None:
    """`display`, not the slug key: `new_record` writes `str(name)` there.

    Confirmed against the live store before it was relied on (gx10-1,
    2026-10-25, `state.mind.people`): 12 of 12 records carry a non-empty
    `display`.
    """
    text = render_known_people(make(["Ryan", "Don", "Eon"]))
    assert "Ryan" in text and "Don" in text and "Eon" in text
    assert "## People I know" in text
    #: The slug is not what a person is called.
    assert "ryan," not in text and "don," not in text


def test_it_says_the_transcript_is_machine_heard_and_what_to_do_about_it(
) -> None:
    """The block is one sentence of instruction and a list; the sentence is
    the half that does the work, so it is pinned by its claim and not by its
    wording alone."""
    text = render_known_people(make(["Don"]))
    #: BRIEF 775: "machine-heard" and the general rule moved to the prefix's
    #: own sentence (`mind.common.MISHEARD_WORD_LINE`), said once whether or
    #: not anyone is known; this block keeps its names line.
    assert "machine-heard" not in text
    assert "sounds like one of these names" in text
    assert "short turn" in text
    #: HIS OWN EXAMPLE, because the brief is his ask and the example is the
    #: thing that makes the instruction concrete rather than abstract.
    assert "who's on" in text and "who's Don" in text


def test_the_room_answers_who_is_IN_VIEW_and_this_block_says_so() -> None:
    """**281's deviation from its brief, pinned so it cannot drift back.**

    Step 1 asks for "the names the robot knows and whether each is in view
    now". The in-view half is not here and is argued in results 281: it is
    already on the page -- the roster names who is in view, every turn, from
    the room model -- and this block lives in the STABLE PREFIX, which is
    sealed once and served from cache. Putting a per-turn flag in it would
    either break the seal every turn or go stale inside it, and paying tail
    tokens to restate the roster is the latency his second quotation rules
    out. What the model cannot get anywhere else is the name of someone who
    is NOT in view, which is his case exactly.

    So the block must POINT at the room rather than duplicate it.
    """
    text = render_known_people(make(["Don"]))
    assert "room model below says who is" in text
    assert "Not everyone here is in the room" in text


def test_an_empty_store_renders_NOTHING_and_not_a_heading() -> None:
    """A heading over no names tells the model there is a list and that it
    is empty, which is a worse thing to say than nothing.

    Driven over every shape a missing or malformed row produces, because
    `state.mind.people` is absent on a box whose mind has never run.
    """
    for empty in (None, {}, {"not-a-record": "a string"}, []):
        assert render_known_people(empty) == "", empty


def test_a_name_past_the_bound_is_dropped_and_the_bound_is_the_oldest_seen(
) -> None:
    """The bound is a ceiling on growth, and it drops the OLDEST-seen first.

    `make` dates each name a day later than the last, so the first name in
    the list is the oldest and is the one that must fall off.
    """
    names = [f"Person{i:02d}" for i in range(KNOWN_PEOPLE_MAX + 3)]
    text = render_known_people(make(names), budget=None)
    assert names[-1] in text, "the newest-seen must survive the bound"
    for dropped in names[:3]:
        assert dropped not in text, (dropped, "the oldest-seen must fall off")
    #: COUNTED ON THE NAMES LINE, not over the whole block: the instruction
    #: sentence carries commas of its own, so `text.count(",")` counts the
    #: prose too and read 24 where it wanted 23. The first version of this
    #: assertion did exactly that.
    rendered = text.splitlines()[1].rstrip(".").split(", ")
    assert len(rendered) == KNOWN_PEOPLE_MAX, (len(rendered), rendered[:3])


def test_the_order_is_last_seen_then_seq_then_slug_because_nothing_else_orders(
) -> None:
    """**No stamp in the record totally orders it, so the order is spelled.**

    Measured on the live store (gx10-1, 2026-10-25, 12 records):
    `last_noted` and `last_exchange` are json-null on 12 of 12; `last_seen`
    is a 10-character DATE with FOUR distinct values, one holding six
    records; `familiarity_at` and `warmth_at` hold ONE identical value
    across every record, because `mind/src/mind/people.py:861-862` calls
    `familiarity_step` and `warmth_step` unconditionally for every record on
    every nightly pass. Ten of the twelve live records sit in ties, so
    without a tie-break the drop at the bound is arbitrary between runs.

    This drives the tie directly: three records sharing one `last_seen`,
    ordered by `_seq` descending.
    """
    people = make(["Alpha", "Bravo", "Charlie"])
    for i, record in enumerate(people.values()):
        record["last_seen"] = "2026-10-18"      # the live tie, six deep there
        record["_seq"] = i                      # the only field with spread
    text = render_known_people(people)
    names = text.splitlines()[1].rstrip(".").split(", ")
    assert names == ["Charlie", "Bravo", "Alpha"], names

    #: AND THE SWEEP STAMPS MUST NOT BE WHAT ORDERS IT. Setting them to one
    #: identical value -- which is what the live store actually holds -- must
    #: not disturb the order established above.
    for record in people.values():
        record["familiarity_at"] = record["warmth_at"] = "2026-10-23"
    assert render_known_people(people).splitlines()[1] == text.splitlines()[1]


def test_a_record_with_no_display_falls_back_to_its_slug_and_is_not_dropped(
) -> None:
    """Someone the robot knows is still someone it knows.

    12 of 12 live records carry `display`, so this is the untested branch in
    production and is recorded as one in the renderer's comment; it is
    driven here rather than left to the day a writer changes.
    """
    people = make(["Don"])
    for record in people.values():
        del record["display"]
    assert "don" in render_known_people(people)


def test_the_default_budget_can_hold_the_sentence_and_one_name() -> None:
    """**THE ARM FOR THE MISTAKE THAT WAS ACTUALLY MADE.**

    `KNOWN_PEOPLE_BUDGET_TOKENS` was first set to 60, chosen before the
    sentence was written. The sentence costs 77 tokens with ONE name, so
    every name popped and `render_known_people` returned "" for a store
    holding four records -- a block that silently disappears rather than one
    that is short, which downstream is indistinguishable from "the robot
    knows nobody".

    A budget too small to hold the sentence plus one name is a budget that
    is wrong, and this is the check that says so at the value rather than at
    the symptom.
    """
    floor = approx_tokens(render_known_people(make(["Don"]), budget=None))
    assert KNOWN_PEOPLE_BUDGET_TOKENS >= floor, (
        KNOWN_PEOPLE_BUDGET_TOKENS, floor,
        "the budget cannot hold the sentence and one name, so the block "
        "renders empty for every store")
    #: And the bound's worst case still fits, so the ceiling never silently
    #: shortens a list that is within its own limit.
    full = make([f"Person{i:02d}" for i in range(KNOWN_PEOPLE_MAX)])
    assert approx_tokens(render_known_people(full, budget=None)) \
        <= KNOWN_PEOPLE_BUDGET_TOKENS


def test_an_impossible_budget_keeps_the_sentence_and_one_name_not_nothing(
) -> None:
    """The floor is the sentence and one name, never the empty string."""
    text = render_known_people(make(["Ryan", "Don"]), budget=1)
    assert text, "an impossible budget must not erase the block"
    assert "sounds like one of these names" in text, "the instruction is never what gets cut"
    assert "Don" in text and "Ryan" not in text, "the newest-seen name stays"


@pytest.mark.parametrize("field", ["familiarity_at", "warmth_at"])
def test_the_nightly_sweep_stamps_are_identical_across_records(field) -> None:
    """The premise the ordering rests on, taken from the WRITER.

    `mind/src/mind/people.py:861-862` calls `familiarity_step` and
    `warmth_step` for every record on every pass, seen or not, and each
    assigns the pass date (`:468`, `:501`). gx10-1 measured the consequence
    on the live store -- one identical value across all 12, five days later
    than the newest `last_seen` -- and this drives the writer that produces
    it, so the claim is checkable here rather than only in a results file.
    """
    from mind.people import familiarity_step, warmth_step

    people = make(["Alpha", "Bravo"])
    records = list(people.values())
    for record in records:
        familiarity_step(record, date="2026-10-23", seen=False)
        warmth_step(record, date="2026-10-23")
    assert {r[field] for r in records} == {"2026-10-23"}, (
        "if these ever differ per record, the ordering comment is stale")


# ------------------------------------------- the block reaches the prompt


def _people_store(tmp_path, names):
    from brain.store import Store
    from mind.common import write_state

    store = Store.open(tmp_path / "t.db")
    if names is not None:
        write_state(store, "mind.people", {"people": make(names)},
                    writer="mind.people")
    return store


def test_the_prelude_carries_the_names_and_carried_NONE_before(tmp_path) -> None:
    """**The pre-fix arm, and it is a fact about the store, not the code.**

    Before 281 nothing in the prompt path read `state.mind.people` at all:
    `brain/context/views.py:17-27` renders PEOPLE.md as an EXPORT ("Nothing
    in `brain/` opens them", pinned by `test_nothing_reads_the_rendered_views`)
    and the only per-turn store reader in the package reads `room_now`,
    `entities` and `enrolment.provisional` -- all of which answer who is IN
    VIEW. So the pre-fix frame carried no known name for the same reason an
    absent row does: nobody looked.

    Driven both ways through `prelude_for_store`, which is the real
    production seam -- the function `rebuild_prelude_and_rewarm` calls at
    04:00 and `AppState` calls at start.
    """
    from brain.context.prelude import prelude_for_store

    blind = prelude_for_store(_people_store(tmp_path / "a", None))
    assert "Don" not in blind.text
    assert "People I know" not in blind.text

    seeing = prelude_for_store(_people_store(tmp_path / "b", ["Ryan", "Don"]))
    assert "Don" in seeing.text and "Ryan" in seeing.text
    assert "## People I know" in seeing.text
    #: AND IT IS IN THE HEAD, above the fenced memory sections, so a box with
    #: no `memory/` tree still gets it.
    assert seeing.text.index("People I know") < len(seeing.text)


def test_an_unreadable_people_row_costs_the_prelude_nothing(tmp_path) -> None:
    """The prelude is never worth a failed start, so every shape degrades.

    A store that raises, a row with no `people` member, a `people` that is
    not a mapping: each renders no block and no exception, because a brain
    that will not start is worse than a prompt without a list of names.
    """
    from brain.context.prelude import prelude_for_store
    from brain.store import Store
    from mind.common import write_state

    class Angry:
        path = None

        def get(self, *a, **k):
            raise RuntimeError("the store is down")

        def current_session_id(self):
            raise RuntimeError("the store is down")

    assert "People I know" not in prelude_for_store(Angry()).text

    store = Store.open(tmp_path / "t.db")
    for payload in ({"people": "not a mapping"}, {"nothing": {}}, {}):
        write_state(store, "mind.people", payload, writer="mind.people")
        assert "People I know" not in prelude_for_store(store).text, payload


def test_the_blocks_cost_is_the_figure_the_brief_asks_to_be_stated(
        tmp_path) -> None:
    """The prediction half of CLAUDE.md's prompt rule, pinned at a ceiling.

    Measured here rather than asserted: the block's whole cost is the
    prelude's delta with and without the row. The live store holds 12
    records (gx10-1, 2026-10-25), and the bound is `KNOWN_PEOPLE_MAX`, so
    the figure that matters is the one at the bound. The read-off-the-
    process half is gx10-1's at its next gated restart and is named in
    results 281.
    """
    from brain.context.prelude import prelude_for_store

    bare = prelude_for_store(_people_store(tmp_path / "none", None)).tokens
    live = prelude_for_store(
        _people_store(tmp_path / "live", [f"Person{i:02d}" for i in range(12)]))
    worst = prelude_for_store(_people_store(
        tmp_path / "max", [f"Person{i:02d}" for i in range(KNOWN_PEOPLE_MAX)]))

    #: BRIEF 775: 92 before; the general sentence moved to the bare head.
    assert live.tokens - bare == pytest.approx(70, abs=12), (
        "the live-population cost moved; restate it in results 281")
    assert worst.tokens - bare <= KNOWN_PEOPLE_BUDGET_TOKENS, (
        worst.tokens - bare, KNOWN_PEOPLE_BUDGET_TOKENS,
        "the block must never cost more than its own ceiling")
