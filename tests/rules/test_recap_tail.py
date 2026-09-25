"""Task 110 B.2: the recap tail — the last exchange, immediately before the
user's new line, inside the uncached tail.

Results 109 B: the robot's own last LINE loses to the layout. B.1 rewrites the
filler header; this candidate puts the line itself back within a few tokens of
the question.

Its content is already in the prompt once, inside the aligned region. This
repeats it BELOW the alignment boundary, where nothing is cached — so unlike
B.1's header it is not free, and the knob defaults to off.
"""

from __future__ import annotations

from brain.context import assembly
from brain.context.history import SessionHistory


def region_with(lines: list[tuple[str, str]]) -> SessionHistory:
    """A region carrying `(label, body)` exchanges, newest last."""
    r = SessionHistory(session_id="reachy", block=1568)
    for i, (label, body) in enumerate(lines):
        r.entries.append(_turn(i, label, body))
    return r


def _turn(i: int, label: str, body: str):
    from brain.context.history import HistoryTurn

    return HistoryTurn(row_id=i + 1, run_id=f"run-{i}", role="user",
                       label=label, line=f"{label}: {body}")


# ------------------------------------------------- the knob


def test_the_knob_defaults_to_no_recap_at_all(monkeypatch):
    """Not an empty block — NO block. A restart that does not name the knob
    changes nothing about the prompt."""
    monkeypatch.delenv(assembly.RECAP_TAIL_ENV, raising=False)
    assert assembly.recap_tail_lines() == 0
    r = region_with([("Ryan", "one"), ("Robot", "two")])
    assert r.recap_lines(assembly.recap_tail_lines()) == []
    assert assembly.render_recap([]) == ""


def test_the_knob_sets_how_many_lines(monkeypatch):
    monkeypatch.setenv(assembly.RECAP_TAIL_ENV, "2")
    assert assembly.recap_tail_lines() == 2
    monkeypatch.setenv(assembly.RECAP_TAIL_ENV, "not-a-number")
    assert assembly.recap_tail_lines() == 0, "a bad value is off, never a default arm"
    monkeypatch.setenv(assembly.RECAP_TAIL_ENV, "99")
    assert assembly.recap_tail_lines() == 8, "and it is bounded"


# ------------------------------------------------- the content


def test_it_is_the_last_lines_by_their_real_lengths_oldest_first():
    """By their REAL lengths: the recap is the lines themselves, not a
    summary, because a summary is a different prompt change with a different
    cost and a different risk."""
    r = region_with([("Ryan", "first"), ("Robot", "second"), ("Ryan", "third")])
    assert r.recap_lines(2) == ["Robot: second", "Ryan: third"]
    block = assembly.render_recap(r.recap_lines(2))
    assert block.startswith(assembly.RECAP_HEAD)
    assert block.endswith("Ryan: third")


def test_it_is_absent_on_the_first_turn_of_a_session():
    """THE CASE THAT MUST CARRY NO BLOCK. A session with no exchange yet has
    nothing to recap, and an empty heading before the user's line would be a
    prompt change for no content."""
    empty = SessionHistory(session_id="fresh", block=1568)
    assert empty.recap_lines(2) == []
    assert assembly.render_recap(empty.recap_lines(2)) == ""


def test_a_session_with_one_line_recaps_that_one_and_does_not_pad():
    r = region_with([("Ryan", "only")])
    assert r.recap_lines(2) == ["Ryan: only"]


def test_it_is_built_from_the_region_not_a_copy_taken_earlier():
    """A recap assembled from a stale copy would show the turn BEFORE last and
    be worse than no recap, because it would look right."""
    r = region_with([("Ryan", "old")])
    before = r.recap_lines(1)
    r.entries.append(_turn(9, "Robot", "new"))
    after = r.recap_lines(1)
    assert before == ["Ryan: old"]
    assert after == ["Robot: new"], "it reads the region, not a snapshot"


# ------------------------------------------------- where it sits


def test_the_slot_sits_immediately_before_the_users_new_line():
    """The whole point of the candidate: the robot's last line back within a
    few tokens of the question."""
    import inspect

    src = inspect.getsource(assembly.ContextAssembler.build)
    #: It is INSERTED at the user slot's index, so it lands immediately before
    #: it whatever else the tail carries.
    assert 'slots.insert([s.name for s in slots].index("user"),' in src
    assert "TailBlock(RECAP_SLOT, recap)" in src


def test_the_recap_is_droppable_and_the_user_line_is_not():
    """Under budget pressure the recap is the right thing to lose: its content
    is already in the region above. The user's line never is."""
    import inspect

    src = inspect.getsource(assembly.ContextAssembler.build)
    assert "TailBlock(RECAP_SLOT, recap)" in src, "no protected= on the recap"
    assert 'TailBlock("user", user, protected=True)' in src


def test_with_the_knob_off_the_slot_list_is_unchanged(monkeypatch):
    """THE DEFAULT PROVABLY CHANGES NOTHING. The slot is not created at all
    when there is nothing to recap, so the tail's slot sequence is what it was
    — which is what `test_live_blocks_are_read_from_the_store_in_the_rules_order`
    asserts, and it passes untouched.
    """
    import inspect

    monkeypatch.delenv(assembly.RECAP_TAIL_ENV, raising=False)
    src = inspect.getsource(assembly.ContextAssembler.build)
    assert "if recap:" in src, "the slot is conditional, not empty-but-present"
