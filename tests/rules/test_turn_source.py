"""TASK 163: `turns.source` names all four robot-written paths, not one.

**THE FAULT.** `turn/engine.py`'s `_turn_source` docstring said `source` "is the
only column that can say" a `role='user'` row is the robot's own impulse rather
than a person's. It said so for ONE of the four paths that write such a row. The
other three returned NULL -- and NULL is ALSO what a person on an unrecognised
channel gets, so for every reader the docstring lists, three classes of the
robot's own turns were indistinguishable from Ryan's. 442 such rows between
2026-09-06T23:34:29Z and 2026-10-13T15:25:45Z (gx10-1, measured without reading
text). No test caught it because **a classifier whose docstring states it is
total was tested against the path somebody remembered.**

**THE THREE RENDER SITES ARE ONE DEFAULT, not three bugs** (gx10-1's framing):
`context/history.py`, `mind_loop/deliver.py`'s grounding block and
`console/index.html` each ATTRIBUTE TO RYAN WHATEVER THEY DO NOT RECOGNISE --
in a history, a grounding block and a UI. Each branched on `== "social"`, so the
three unnamed paths fell through to his label. Naming the sources without fixing
all three would have been worse than leaving them NULL: a NULL that falls
through does not claim to be labelled.

**FOUR SPELLINGS OF THE SOURCE SET, AND WHY NONE CAN BE AN IMPORT.**
`turn/engine.py:96` imports `context.history`, so that module importing
`turn.states` back is a cycle -- the same bind `social/rows.py` is in. And
`console/index.html` is JavaScript, which cannot import Python at all. So the
set is spelled in four places and held equal HERE, the `row_keys` arrangement.
`context/history.py:222`'s `SOCIAL_SOURCE` was held equal by NOTHING before
this file: the existing test (`test_social_submit.py:338-340`) covers `states`,
`social/rows`, `submit` and `deliver`, and not the render site with the worst
blast radius.
"""

from __future__ import annotations

import json
import pathlib
import re
import sqlite3

import pytest
from brain.context import history as history_mod
from brain.mind_loop import deliver as deliver_mod
from brain.mind_loop import inner_life as il_mod
from brain.mind_loop import presence as presence_mod
from brain.mind_loop import timers as timers_mod
from brain.social import submit as submit_mod
from brain.store import Store
from brain.turn import engine as engine_mod
from brain.turn import states

REPO = pathlib.Path(__file__).resolve().parents[2]
SCHEMA = REPO / "brain" / "src" / "brain" / "store" / "schema.sql"
MIGRATION_0021 = (REPO / "brain" / "src" / "brain" / "store" / "migrations"
                  / "0021_turns_source_internal_paths.sql")
MIGRATION_0023 = (REPO / "brain" / "src" / "brain" / "store" / "migrations"
                  / "0023_turns_source_inner_life.sql")
MIGRATION_0025 = (REPO / "brain" / "src" / "brain" / "store" / "migrations"
                  / "0025_turns_source_timer.sql")
MIGRATION_0029 = (REPO / "brain" / "src" / "brain" / "store" / "migrations"
                  / "0029_turns_superseded_by.sql")
CONSOLE = REPO / "console" / "index.html"

#: The four production builders, each called for real. A hand-built `Turn` would
#: be the invented-shape fault: the classifier reads `trigger` and `via` by name
#: and a fixture that spelled them itself would agree with a reader that spelled
#: them the same wrong way.
def _builders(store: object) -> dict[str, object]:
    #: `proposer_turn` takes the STORE, `now` and `observation` -- its real
    #: signature, read rather than remembered: my first version of this fixture
    #: passed the observation positionally and died on
    #: `missing 2 required keyword-only arguments`, which is the cheap version
    #: of the fault this whole file is about (a caller built from memory).
    class _Wake:
        text = "Ryan just arrived"
        directive = None
        row_id = 7

    from brain.mind_loop.loop import MindConfig, MindLoop

    loop = MindLoop(store=store, gateway=None, engine=None,
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=lambda: 0.0)
    return {
        "social": submit_mod.remark_turn(),
        "presence": presence_mod.turn_for(_Wake(), session_id="reachy"),
        "iv_proposal": deliver_mod.proposer_turn(
            store, now=0.0, observation="the kitchen tap is dripping again"),
        "iv_proposal_deliver": deliver_mod.deliver_turn(
            {"block": "an impulse", "directive": "say it plainly", "run": "r1"},
            session_id="reachy"),
        #: BRIEF 429: the fifth internal path, the inner life's pass.
        "inner_life": il_mod.InnerLife(loop).turn(il_mod.Trigger(
            il_mod.TRIGGER_ENDED, "the conversation ended", "think about it")),
        #: BRIEF 535: the sixth, a timer he set firing.
        "timer": timers_mod.TimerFirer(store, lambda: None, session_id="reachy").turn_for(
            {"id": "timer pasta", "do": "say the pasta timer is up", "timer": {
                "label": "pasta"}, "schedule": {"repeat": "once"}, "next_due_ts": 0.0},
            now=0.0, run_id="t1"),
    }


@pytest.fixture()
def builders(tmp_path):
    """The four production builders, one of which needs a real store."""
    return _builders(Store.open(tmp_path / "hexapod.db"))


# ------------------------------------------------- the classifier is TOTAL


def test_EVERY_PRODUCTION_ROBOT_BUILDER_GETS_ITS_OWN_SOURCE(builders) -> None:
    """The headline, driven through all four real builders.

    RED on the pre-fix tree for three of the four: `presence`, `iv_proposal`
    and `iv_proposal_deliver` returned None. `bench/152/reverse_apply.py`
    arm `turn_source` proves that on the source itself.
    """
    got = {name: engine_mod._turn_source(turn) for name, turn in builders.items()}
    assert got == {
        "social": "social",
        "presence": "presence",
        "iv_proposal": "iv_proposal",
        "iv_proposal_deliver": "iv_proposal_deliver",
        "inner_life": "inner_life",
        "timer": "timer",
    }, got


def test_THE_FOUR_SOURCES_ARE_DISTINCT(builders) -> None:
    """Four builders that each produce SOMETHING is not the test.

    The brief asked for a single `proposer` over both `deliver.py` turns. That
    would make "which of the two spoke" unanswerable while every other arm here
    stayed green, so the distinctness is asserted on its own.
    """
    got = [engine_mod._turn_source(t) for t in builders.values()]
    assert len(set(got)) == 6, got
    assert None not in got


def test_THE_MAPPING_IS_INJECTIVE_so_a_FUTURE_MERGE_GOES_RED() -> None:
    """No two triggers may share a source. This is the arm that fails if
    somebody later folds two paths into one bucket -- the widening brief 163's
    own step 1 forbids."""
    values = list(states.ROBOT_TURN_SOURCES.values())
    assert len(values) == len(set(values)), states.ROBOT_TURN_SOURCES


def test_EVERY_TRIGGER_IN_THE_TABLE_IS_A_REAL_ADMISSION_TRIGGER() -> None:
    """`PRIORITY` is the one list of triggers, so a typo in the table cannot
    hide: it would be a key the admission table has never heard of."""
    #: BRIEF 432 restores the check 429 relaxed: `inner_life` is in `PRIORITY`
    #: at 35, on the robot's side of `test_rest_asleep.py`'s partition.
    for trigger in states.ROBOT_TURN_SOURCES:
        assert trigger in states.PRIORITY, trigger


def test_A_PERSONS_TURN_IS_UNCHANGED_AND_AN_UNKNOWN_CHANNEL_IS_STILL_NULL() -> None:
    """The control. A classifier that returned a robot source for everything
    would pass every arm above."""
    class _Turn:
        trigger = "voice"
        via = "voice"

    class _Web:
        trigger = "web"
        via = "web"

    class _Odd:
        trigger = "voice"
        via = "carrier-pigeon"

    assert engine_mod._turn_source(_Turn()) == "voice"
    assert engine_mod._turn_source(_Web()) == "web"
    #: An unrecognised channel stays NULL -- which is also what the 442
    #: historical internal rows read, and why they are NOT relabelled.
    assert engine_mod._turn_source(_Odd()) is None


def test_A_FIFTH_INTERNAL_PATH_READS_NULL_rather_than_joining_a_bucket() -> None:
    """`inner_voice` and `ritual` are in `PRIORITY` and build no turn today. If
    one ever does, it must appear as an unlabelled row -- visible -- not folded
    into an existing name."""
    class _Future:
        trigger = "ritual"
        via = None

    assert "ritual" not in states.ROBOT_TURN_SOURCES
    assert engine_mod._turn_source(_Future()) is None


# ------------------------------------- the four spellings, held equal here


def test_THE_SOURCE_SET_IS_THE_SAME_IN_ALL_FOUR_PLACES() -> None:
    """`turn.states`, `context.history`, `mind_loop.deliver` and the console's
    JavaScript. None of the three can import the first (two would be cycles and
    one is another language), so this is what keeps them from drifting."""
    canonical = set(states.ROBOT_TURN_SOURCES.values())

    assert set(history_mod.ROBOT_ROW_MARKERS) == canonical, (
        "context/history.py's renderer would fall through to RYAN'S LABEL for "
        "the sources it is missing")
    assert set(deliver_mod.ROBOT_GROUNDING) == canonical, (
        "the grounding block would show the inner voice the robot's own turn "
        "as something Ryan said")

    #: The console is JavaScript: parsed out of the file, because it cannot
    #: import and a comment claiming the lists agree is not a check.
    found = re.search(r"const ROBOT_SOURCES = \[([^\]]*)\]", CONSOLE.read_text("utf-8"))
    assert found is not None, "the console's robot-source list is gone or renamed"
    in_js = {piece.strip().strip('"').strip("'") for piece in found.group(1).split(",")
             if piece.strip()}
    assert in_js == canonical, (f"console/index.html disagrees: {sorted(in_js)}")


def test_HISTORYS_OWN_SOCIAL_SOURCE_IS_HELD_EQUAL_which_it_was_not_before_163() -> None:
    """`context/history.py:222` carries its own `SOCIAL_SOURCE = "social"` and
    no test named it, in the file whose own comment calls this "THE ONE PLACE A
    WRONG LABEL PUTS THE ROBOT'S WORDS IN RYAN'S MOUTH"."""
    assert history_mod.SOCIAL_SOURCE == states.SOCIAL_SOURCE == "social"


# ------------------------------------------- the three readers, driven


def test_THE_HISTORY_RENDERER_PUTS_NO_ROBOT_TURN_UNDER_RYANS_LABEL() -> None:
    """Driven through the renderer for each robot source, which is what the two
    `== SOCIAL_SOURCE` branches made impossible for three of the four."""
    for source in states.ROBOT_TURN_SOURCES.values():
        marker = history_mod.ROBOT_ROW_MARKERS[source]
        assert marker is None or marker.startswith("["), (source, marker)


def test_THE_RENDERER_PUTS_ALL_FOUR_UNDER_THE_ROBOT_LABEL_AND_NULL_UNDER_HIS() -> None:
    """**The arm that reproduces the history defect, driven through `_entry`.**

    My first attempt at covering this asserted the TABLE's keys, which stayed
    true when the BRANCH was reverted -- so `bench/152/reverse_apply.py
    history_site` came back exit 0 and the fix had no test that could fail for
    it. That is the fault this whole task is about, committed inside its own
    test file: a fix validated against a mutant of itself rather than against
    the defect. This drives the renderer per source, which is what goes red.

    The NULL control is load-bearing: the 442 historical internal rows are NOT
    relabelled by 163, so they must keep reading under the person's label
    exactly as they did yesterday.
    """
    renderer = history_mod.SessionHistory(session_id="reachy", block=1568)
    for source in states.ROBOT_TURN_SOURCES.values():
        entry = renderer._entry(1, "r1", "user", {
            "role": "user", "source": source,
            "text": "the robot's own words", "speaker": None})
        if source == history_mod.PRESENCE_SOURCE:
            #: BRIEF 383 made a presence wake a NOTE, unlabelled; BRIEF 398
            #: takes the note out of the conversation entirely -- it reaches
            #: the model in its own turn's system position, never as a line.
            assert entry is None, (source, entry)
            continue
        assert entry is not None, source
        assert entry.label == renderer.robot_label, (
            f"a {source} row renders under {entry.label!r}, not the robot's -- "
            f"the model would read the robot's own turn as something Ryan said")
        assert entry.label != history_mod.USER_LABEL, source
        assert "Ryan" not in entry.line, (source, entry.line)

    #: THE CONTROL, and the reason backfill was refused: NULL is every internal
    #: path written before 163 AND a person on a channel we do not recognise,
    #: and 163 does not change how either renders.
    plain = renderer._entry(2, "r2", "user", {
        "role": "user", "source": None, "text": "hi", "speaker": None})
    assert plain.label == history_mod.USER_LABEL
    assert "hi" in plain.line

    #: And `presence` renders no line at all (BRIEF 398), its text included.
    kept = renderer._entry(3, "r3", "user", {
        "role": "user", "source": "presence",
        "text": "Ryan just arrived", "speaker": None})
    assert kept is None, kept


def test_PRESENCE_KEEPS_ITS_TEXT_AND_THE_OTHER_TWO_DO_NOT() -> None:
    """A deliberate asymmetry, recorded so it is not "tidied" away: `wake.text`
    is a short description of what the robot noticed and is worth keeping;
    the other two carry our own directive text."""
    assert history_mod.ROBOT_ROW_MARKERS["presence"] is None
    assert history_mod.ROBOT_ROW_MARKERS["social"] is not None
    assert history_mod.ROBOT_ROW_MARKERS["iv_proposal"] is not None
    assert history_mod.ROBOT_ROW_MARKERS["iv_proposal_deliver"] is not None
    assert history_mod.ROBOT_ROW_MARKERS["inner_life"] == "[thought to itself]"
    assert deliver_mod.ROBOT_GROUNDING["presence"][1] is None


def test_NO_GROUNDING_PHRASE_CLAIMS_THE_ROBOT_SPOKE_FIRST_EXCEPT_THE_REMARK() -> None:
    """The reason the phrases are a table and not one shared marker: "spoke
    first, unprompted" is true of a remark and FALSE of a presence wake, so
    folding them would have put a precise lie in front of the inner voice."""
    for source, (who, _marker) in deliver_mod.ROBOT_GROUNDING.items():
        assert who.startswith("you ("), (source, who)
        if source != "social":
            assert "spoke first" not in who, (source, who)
    assert "spoke first" in deliver_mod.ROBOT_GROUNDING["social"][0]


def test_THE_GROUNDING_BLOCK_LABELS_ALL_FOUR_AND_STILL_SAYS_RYAN_FOR_HIS(tmp_path) -> None:
    """End to end through `grounding_block`, which is the reader 137 E2 called
    "the one with no test of its own"."""
    store = Store.open(tmp_path / "hexapod.db")
    for i, source in enumerate(["voice", *states.ROBOT_TURN_SOURCES.values()]):
        store.append("turns", {
            "session_id": "reachy", "role": "user", "turn_seq": i,
            "text": f"text for {source}", "source": source,
        }, writer="brain.turn")
    block = deliver_mod.grounding_block(store, now=0.0, session_id="reachy")
    assert "- Ryan: text for voice" in block, block
    for source in states.ROBOT_TURN_SOURCES.values():
        who = deliver_mod.ROBOT_GROUNDING[source][0]
        assert who in block, (source, block)
    #: And his line is the ONLY one attributed to him.
    assert block.count("- Ryan:") == 1, block


# -------------------------------------------- the CHECK, and the rebuild


def _check_values(text: str) -> set[str]:
    """The `source` CHECK's declared values, parsed out of the SQL."""
    found = re.search(r"source\s+TEXT CHECK \(source IS NULL OR source IN\s*\(([^)]*)\)",
                      text, re.S)
    assert found is not None, "the source CHECK could not be found"
    return {piece.strip().strip("'") for piece in found.group(1).split(",") if piece.strip()}


def _check_order(text: str) -> list[str]:
    """The CHECK's values IN ORDER, which a set comparison cannot see."""
    found = re.search(r"source\s+TEXT CHECK \(source IS NULL OR source IN\s*\(([^)]*)\)",
                      text, re.S)
    assert found is not None
    return [piece.strip().strip("'") for piece in found.group(1).split(",")
            if piece.strip()]


def test_THE_SCHEMA_AND_THE_MIGRATION_DECLARE_THE_SAME_EIGHT_VALUES() -> None:
    """Seven VALUES, eight states: NULL is admitted by `source IS NULL OR ...`
    and is not a member of the tuple. This file's own migration said "seven
    states" twice before it was corrected, and the brief's first count said six.
    """
    seven = {"voice", "web", "overheard", "social",
             "presence", "iv_proposal", "iv_proposal_deliver"}
    #: BRIEF 429: 0023 appends `inner_life`; 0021 stays the seven it shipped.
    #: BRIEF 535: 0025 appends `timer`; 0023 stays the eight it shipped.
    eight = seven | {"inner_life"}
    wanted = eight | {"timer"}
    assert _check_values(SCHEMA.read_text("utf-8")) == wanted
    assert _check_values(MIGRATION_0025.read_text("utf-8")) == wanted
    assert _check_order(MIGRATION_0025.read_text("utf-8")) == _check_order(
        SCHEMA.read_text("utf-8"))
    assert _check_values(MIGRATION_0023.read_text("utf-8")) == eight
    assert _check_values(MIGRATION_0021.read_text("utf-8")) == seven
    assert len(wanted) == 9
    #: Every robot source the classifier can emit is in the domain, or the
    #: first such turn on the live robot is an IntegrityError.
    assert set(states.ROBOT_TURN_SOURCES.values()) <= wanted


def test_QUIET_GATES_VERBATIM_QUOTE_OF_THE_CHECK_IS_ACTUALLY_VERBATIM() -> None:
    """**THIS CITATION HAS GONE STALE TWICE AND IT IS LOAD-BEARING.**

    `tools/quiet_gate.py` quotes the `turns.source` CHECK in a comment and
    slices all three of its buckets out of a tuple it says matches that quote.
    The comment said THREE values until 2026-10-13 (`social` arrived in
    migration 0020 and nobody swept it) and FOUR until 2026-10-14 (task 163's
    0021 added three and the tuple was widened in the same edit while the quote
    was not). Both times the tuple was right and the sentence claiming to quote
    the schema was wrong, which is worse than no citation: a reader checks the
    comment instead of the file.

    A comment that keeps rotting gets pinned rather than re-written a third
    time. This parses the VALUES out of the comment and compares them with the
    values parsed out of `schema.sql`, so the next migration either sweeps the
    quote or goes red here.
    """
    text = (REPO / "tools" / "quiet_gate.py").read_text("utf-8")
    #: The comment block ABOVE the tuple -- bounded at the assignment, so this
    #: reads the citation and not the code it describes.
    head, sep, _ = text.partition("TURN_SOURCES = (")
    assert sep, "quiet_gate.py's TURN_SOURCES assignment is gone or renamed"
    quoted = re.findall(r"'([a-z_]+)'", head[head.rindex("the `turns.source` CHECK"):])
    schema_values = _check_values(SCHEMA.read_text("utf-8"))
    assert quoted, "the comment no longer quotes any value from the CHECK"
    assert set(quoted) == schema_values, (
        f"quiet_gate.py's 'verbatim' quote of the CHECK says {sorted(set(quoted))} "
        f"and schema.sql says {sorted(schema_values)} -- sweep the comment")
    #: And the ORDER, because the buckets are positional slices of it.
    assert tuple(quoted) == tuple(_check_order(SCHEMA.read_text("utf-8"))), (
        "the comment's ORDER differs from the schema's, and the buckets are "
        "positional slices")


def test_THE_LIVE_STORE_ACCEPTS_EVERY_VALUE_THE_CLASSIFIER_EMITS(tmp_path) -> None:
    """The CHECK is the reason this was a two-part change (137 E2 found it with
    an IntegrityError rather than by reading the schema). Driven by WRITING one
    row per value through the store's own writer."""
    store = Store.open(tmp_path / "hexapod.db")
    for i, source in enumerate(states.ROBOT_TURN_SOURCES.values()):
        store.append("turns", {"session_id": "reachy", "role": "user",
                               "turn_seq": i, "text": "x", "source": source},
                     writer="brain.turn")
    rows = store.query("turns", where={"session_id": "reachy"}, order="id")
    assert sorted(str(r["source"]) for r in rows) == sorted(
        states.ROBOT_TURN_SOURCES.values())


def test_AN_UNDECLARED_SOURCE_IS_STILL_REFUSED(tmp_path) -> None:
    """The CHECK must still be a CHECK. A migration that widened it to anything
    would pass every arm above."""
    store = Store.open(tmp_path / "hexapod.db")
    with pytest.raises(sqlite3.IntegrityError):
        store.append("turns", {"session_id": "reachy", "role": "user",
                               "turn_seq": 0, "text": "x", "source": "proposer"},
                     writer="brain.turn")


def test_THE_REBUILD_KEEPS_EVERY_COLUMNS_VALUE(tmp_path) -> None:
    """**0020's own lesson, driven.** A rebuild that copied an older migration's
    column list would have destroyed every `speech_outcome` and every proposal
    attribution with nothing failing at the time. So the migration's SQL is run
    AGAIN over a store holding a row with every column filled, and the VALUES
    are asserted back -- not the shape."""
    path = tmp_path / "hexapod.db"
    store = Store.open(path)
    store.append("turns", {
        "session_id": "reachy", "role": "user", "turn_seq": 3,
        "text": "the kitchen tap", "speaker": "speaker_1",
        "speaker_epoch": "e1", "source": "presence", "run_id": "r0f3a91c4b2d6",
        "speech_outcome": "spoken", "spoken_ms": 640, "chunks": 2,
        "source_proposal_run": "r7e12b4d80a35",
    }, writer="brain.turn")
    before = store.query("turns", where={"session_id": "reachy"}, order="id")[0]

    conn = sqlite3.connect(path)
    conn.executescript(MIGRATION_0023.read_text("utf-8"))
    #: BRIEF 535: and 0025, the same rebuild one value wider.
    conn.executescript(MIGRATION_0025.read_text("utf-8"))
    #: BRIEF 687: and 0029, which adds `superseded_by` (NULL on this row) and
    #: must carry every one of the fifteen columns before it.
    conn.executescript(MIGRATION_0029.read_text("utf-8"))
    conn.close()

    after = Store.open(path).query("turns", where={"session_id": "reachy"}, order="id")[0]
    assert dict(after) == dict(before), (
        "the rebuild changed a row: " + json.dumps(
            {k: [before.get(k), after.get(k)] for k in set(before) | set(after)
             if before.get(k) != after.get(k)}, default=str))
    #: And the FTS index is usable afterwards, since the rebuild drops and
    #: recreates it.
    assert Store.open(path).query("turns", where={"session_id": "reachy"})
