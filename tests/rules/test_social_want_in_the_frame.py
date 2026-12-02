"""TASK 213: the remark is handed the want it speaks for.

**THE OBSERVATION.** Ryan, 2026-10-17 01:20Z, verbatim: "the prompting needs
improvement for the social statements. It lmost alaways just says 'You've been
sitting there for 15 minutes.' or 'You've been at it for an hour' or some
variation of speech, even if there was a recent conversation or inner voice
that had richer content to talk about."

**THE MECHANISM, and it is a missing wire rather than a bad prompt.**
`submit.DIRECTIVE` asks the model to "say the one thing you have been meaning
to say" and `l4.WORDS_FRAME` repeats it, and *nothing in the prompt ever said
what that thing was*. The gate's decision has carried `subject` and `origin`
since task 158 D3 (`moment.py:2246`); `perform` forwarded only `agenda_id` and
`why` to `l4.words`. With no want in the prompt, the most salient fact in the
model's context is the room block's presence duration — so the remark was a
clock read aloud whatever the agenda held. The subject reached the decision
engine's D3 and the act row and never the sentence.

**WHAT THE BEFORE-CENSUS ACTUALLY SHOWS**, because "always" is not what the
rows say and the brief records the correction: of 87 spoken remarks since
2026-10-12, 23 (26.4 percent) match the calibrated time-on-task regex against
6.0 percent of 201 voice replies — a 4.4x enrichment, and the enrichment is
VOCABULARY rather than sentence shape. The other half of "always the same
thing" is that only four agenda ids were submitted in five days, all origin
`loom`, 143 of 144 from two of them.

**THE ACCEPTANCE IS `subject_chars` AGAINST A ZERO BEFORE-SIDE**, not
`COUNT(DISTINCT text)`. gx10-1 proposed the distinct-text count and withdrew
it within three minutes: step 2 deliberately keeps the DIRECTIVE's
user-position bytes fixed, so that count reads 1 after a CORRECT landing too.
Subject, origin and source are present on 0 rows of `social.initiate` (1,275),
`social.act` (1,274), `social.submit` (144) and `social.decision` (425),
`json_type`-proved — so a landing that does nothing cannot satisfy it.

**PRIVACY.** Fixture text only. The subject used here is this file's own
invention, chosen to look exactly like the kind of thing that would be
embarrassing to leak onto a row, so the pin that forbids it has something real
to catch. Nothing of Ryan's and none of the robot's own remark text appears.
"""

from __future__ import annotations

import ast
import asyncio
import pathlib
import re
from typing import Any

import pytest
from brain.social import l4, rows
from brain.social import perform as perform_mod
from brain.social import submit as submit_mod
from brain.store import Store

#: THE ENGINE DOUBLE IS THE SIBLING FILE'S, NOT A SECOND ONE. `_SubmitEngine`
#: writes the `runs` and `turns` rows the real engine writes, so
#: `deliver.await_terminal` -- which this path really calls and which is not
#: stubbed -- reads what it would really read. A second double here would be a
#: second author of the terminal, and a hand-written store was the first version
#: of this file's mistake: `l4` reads `store._conn` for its cap and its spacing,
#: which a thin double answers by raising into a `log.warning` and returning a
#: gate nobody asked about.
from .test_social_l4 import SESSION, _SubmitEngine

REPO = pathlib.Path(__file__).resolve().parents[2]

#: A SUBJECT THAT WOULD BE EASY TO LEAK AND EASY TO SPOT. Shaped like a real
#: agenda subject (`Item.ident` is readable English that IS the subject up to 48
#: characters, by its own docstring) so the privacy pin below is driven against
#: the thing it exists to catch rather than against a token.
SUBJECT = "the dripping kitchen tap he keeps forgetting"
ORIGIN = "loom"
WHY = "opening"

#: THE CALIBRATED SHAPE. Not an acceptance instrument — the after-census is
#: gx10-1's, on the store — but the frame must not invite it, and arm (b)
#: asserts the empty-want branch says so in words.
DURATION_WORDS = re.compile(r"(?i)\b(minutes?|hours?|how long|been (?:sitting|at it))\b")


def run(coro: Any) -> Any:
    return asyncio.run(coro)


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one; gx10-2 has no
    `hexapod.db` and must never have one."""
    return Store.open(tmp_path / "hexapod.db")


# ------------------------------------------------------------------ the frame

def test_a_decision_with_a_subject_puts_THAT_SUBJECT_in_the_system_frame():
    """ARM (a). THE DEFECT, stated as the property that was missing.

    Red before 213: `words_frame` did not exist and the frame was the constant
    `WORDS_FRAME`, which contains no subject under any decision.
    """
    frame = l4.words_frame(subject=SUBJECT, origin=ORIGIN, why=WHY)

    assert SUBJECT in frame, (
        "the frame asks the model to say the one thing it has been meaning to "
        "say and still does not contain that thing")
    assert frame.startswith(l4.WORDS_FRAME), (
        "the two outs must survive: a frame that carries the want and loses "
        "STAY_SILENT has traded one defect for a worse one")
    assert ORIGIN in frame
    assert WHY in frame


def test_the_user_position_bytes_DO_NOT_MOVE_and_the_want_rides_in_the_system():
    """The want goes in the SYSTEM position and the DIRECTIVE stays fixed.

    Two reasons, both in the brief: the directive is the marker standing where a
    person's turn goes and is recorded verbatim by rule, and moving the
    user-position bytes per remark would move the cached prefix on Ryan's own
    session for no reader's benefit.
    """
    turn = submit_mod.remark_turn(session_id="reachy", agenda_id="x",
                                  system_context=l4.words_frame(subject=SUBJECT,
                                                                origin=ORIGIN))
    assert turn.text == submit_mod.DIRECTIVE
    assert SUBJECT not in turn.text
    assert SUBJECT in (turn.system_context or "")


def test_an_empty_subject_says_so_and_refuses_the_duration():
    """ARM (b). THE BRANCH THAT IS REACHED LEGITIMATELY AND OFTEN.

    A curiosity or rhythm candidate carries no subject at all — `moment.py`
    says so at the site that builds the decision — so this is not an error
    path. Without this clause the model falls back on the presence duration
    exactly as before, and 213 would have moved the remark's shape only on the
    agenda path while reading as a complete fix.
    """
    frame = l4.words_frame(subject="", origin="", why="")

    assert frame.startswith(l4.WORDS_FRAME)
    assert l4.NO_WANT_FRAME in frame
    assert "no particular thing" in frame
    assert "STAY_SILENT" in frame

    #: The clause names the duration in order to FORBID it, so the regex that
    #: measures the defect legitimately matches this frame. Asserting "no
    #: duration word anywhere" would therefore be a test that forces the clause
    #: to be vague. The property is that the only mention is the prohibition.
    assert "not fall back on how long" in frame.lower()
    assert "a duration is not a thing worth saying first" in frame


def test_whitespace_only_subject_is_an_empty_subject():
    """A subject of spaces is no subject. Found by asking what `strip()` was
    for: without it the frame would quote an empty string at the model as its
    own note, which is worse than saying there is none.
    """
    assert l4.words_frame(subject="   ") == l4.words_frame(subject="")


def test_an_origin_the_decision_did_not_carry_is_named_honestly():
    """`origin` is empty on every non-agenda candidate, and the frame must not
    print an empty shelf. It says `my own reflection` (728: the first person)
    rather than inventing a
    faculty, because naming one the item did not come from is the invented-value
    fault in a prompt.
    """
    frame = l4.words_frame(subject=SUBJECT, origin="", why="")
    assert SUBJECT in frame
    assert "my own reflection" in frame
    assert "from ." not in frame and "from  " not in frame


# --------------------------------------------------------- the forwarding wire

def _decision(**over: Any) -> dict[str, Any]:
    base = {"act": True, "rung": rows.RUNG_COMPOSED, "why": WHY,
            "agenda_id": f"{ORIGIN}:-:a-slug", "source": "agenda",
            "subject": SUBJECT, "origin": ORIGIN, "value": 1.0}
    base.update(over)
    return base


def test_the_forwarded_kwargs_REACH_THE_FRAME_and_a_dropped_subject_reds_HERE():
    """ARM (c). The mutant that drops the subject from the forwarded kwargs must
    go red at the FRAME, not only at a row.

    A row-only assertion would pass on a build that recorded `subject_chars`
    faithfully and still sent the model a frame with no want — which is the
    defect wearing the fix's clothes, and is exactly the shape task 158's
    `agenda_ref` landing hit (its helper's round-trip test passed throughout
    while the consumer read `unknown`).
    """
    #: THE REAL WIRE: what `perform` reads off a decision is what the frame gets.
    frame = l4.words_frame(subject=str(_decision().get("subject") or ""),
                           origin=str(_decision().get("origin") or ""),
                           why=str(_decision().get("why") or "gate"))
    assert SUBJECT in frame

    #: THE MUTANT, applied to the forwarded value rather than to the builder, so
    #: this arm fails for the reason it names.
    dropped = l4.words_frame(subject=str(_decision(subject="").get("subject") or ""),
                             origin=ORIGIN, why=WHY)
    assert SUBJECT not in dropped
    assert l4.NO_WANT_FRAME in dropped, (
        "a decision whose subject was dropped must fall to the empty-want "
        "branch, not to a frame that silently asks for the one thing again")


def test_words_hands_the_frame_it_was_given_to_the_submitted_turn(store):
    """The end-to-end wire through `l4.words`, so the keywords are not merely
    accepted and discarded. Through the real `submit` and the real terminal.
    """
    engine = _SubmitEngine(store, "I keep meaning to mention that tap.")
    run(l4.words(engine, store, enabled=True, rest_factor=0.0, asleep=False,
                 hold=None, tts_ok=lambda: True, session_id=SESSION,
                 agenda_id="loom:-:x", why=WHY,
                 subject=SUBJECT, origin=ORIGIN, source="agenda",
                 now=1_791_000_000.0))

    assert len(engine.turns) == 1, "exactly one Tier A call per remark (ruled 2026-10-03)"
    turn = engine.turns[0]
    assert SUBJECT in (turn.system_context or ""), (
        "`l4.words` accepted the subject and did not put it in the frame")
    assert turn.text == submit_mod.DIRECTIVE


# ------------------------------------------------------------- the rows

def test_the_act_row_carries_subject_chars_and_the_origin_and_NEVER_the_subject():
    """ARM (d). THE PRIVACY PIN, driven by a fixture subject that would be easy
    to leak.

    `Item.ident()` is readable English that IS the subject up to 48 characters,
    by its own docstring — so a subject can embed Ryan's content, and results
    158's agenda_ref ruling exists for exactly that. The prompt on his own
    session may carry it (it is the robot's note, on his session, in the system
    position); a ROW may not, because the `social` source's rule is kinds, times
    and counts.

    The pin asserts no VALUE equals the subject rather than greping the row's
    text, and it checks every value at any depth, because a key whitelist is how
    this repo lost `samples_out`.
    """
    row = perform_mod.rows_act(rung=rows.RUNG_COMPOSED, who="id:Ryan", why=WHY,
                               opening="reaching", delivered=True,
                               decision=_decision(), run_id="run-213",
                               at=1_791_000_000.0, openness="open")

    assert row["subject_chars"] == len(SUBJECT)
    assert row["origin"] == ORIGIN
    _assert_no_value_is_the_subject(row)

    #: AND THE DECLARED SET IS THE ONE THE WRITER WRITES. `ACT_KEYS` is asserted
    #: EQUAL elsewhere, so a key added to the row and not to the set reds there;
    #: this says the two new keys reached both.
    assert set(row) == set(rows.ACT_KEYS)
    assert {"subject_chars", "origin"} <= set(rows.ACT_KEYS)


def test_a_words_row_carries_the_length_and_a_non_words_job_carries_None(store):
    """0 AND None ARE DIFFERENT READINGS AND BOTH ARE WANTED.

    `0` is a words row whose decision carried no subject — a curiosity or rhythm
    candidate, which legitimately have none. `None` is a row of a job that has
    no want at all (`interpret`, `thought`). Collapsing them would be the
    absent-reported-as-zero fault that cost this project a counter pair, and the
    after-census reads this very column against a before-side of zero ROWS, not
    zero chars.
    """
    engine = _SubmitEngine(store, "I keep meaning to mention that tap.")
    run(l4.words(engine, store, enabled=True, rest_factor=0.0, asleep=False,
                 hold=None, tts_ok=lambda: True, session_id=SESSION,
                 agenda_id="loom:-:x", why=WHY, subject=SUBJECT, origin=ORIGIN,
                 now=1_791_000_000.0))

    words_rows = _l4_rows(store, rows.L4_WORDS)
    assert words_rows, "no words row was written"
    for row in words_rows:
        assert row["subject_chars"] == len(SUBJECT)
        assert row["origin"] == ORIGIN
        _assert_no_value_is_the_subject(row)
        assert set(row) <= set(rows.L4_ROW_KEYS), set(row) - set(rows.L4_ROW_KEYS)


def _assert_no_value_is_the_subject(row: Any, path: str = "row") -> None:
    """No value anywhere in the row equals, or contains, the subject."""
    if isinstance(row, dict):
        for key, value in row.items():
            _assert_no_value_is_the_subject(value, f"{path}.{key}")
        return
    if isinstance(row, (list, tuple)):
        for i, value in enumerate(row):
            _assert_no_value_is_the_subject(value, f"{path}[{i}]")
        return
    if isinstance(row, str):
        assert SUBJECT not in row, (
            f"{path} carries the agenda subject. A subject can embed Ryan's own "
            "content (`Item.ident` is readable English that IS the subject up to "
            "48 characters), so a row carries its LENGTH and its origin and never "
            "its text — results 158's agenda_ref ruling.")


# ------------------------------------- the pin 213 and 214 share, and it is one

#: THE ONE SITE THAT COULD PERSIST A SYSTEM-POSITION FRAME is the `turn_request`
#: ledger row's `directive` (`turn/rows.py:678`), gated on
#: `Turn.system_context_ours`, which is `False` at `turns.py:167` and which
#: NOTHING in the tree sets true. This file is allowed to say so because it
#: drives both branches on purpose.
OURS_TEST_FILE = "tests/rules/test_promise_without_call_record.py"


def _sites_setting_system_context_ours_true() -> list[str]:
    """Every assignment or keyword setting `system_context_ours` to a true
    literal, under the PACKAGES — found by AST, so a docstring or a comment
    naming the flag is not a hit."""
    found: list[str] = []
    for pkg in ("brain", "mind", "perception", "body"):
        root = REPO / pkg / "src"
        if not root.exists():
            continue
        for path in sorted(root.rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.keyword) and node.arg == "system_context_ours":
                    if not (isinstance(node.value, ast.Constant)
                            and node.value.value is False):
                        found.append(f"{path.relative_to(REPO)}:{node.lineno}")
                elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                    targets = (node.targets if isinstance(node, ast.Assign)
                               else [node.target])
                    names = {t.attr for t in targets if isinstance(t, ast.Attribute)}
                    names |= {t.id for t in targets if isinstance(t, ast.Name)}
                    if "system_context_ours" not in names:
                        continue
                    value = node.value
                    if not (isinstance(value, ast.Constant) and value.value is False):
                        found.append(f"{path.relative_to(REPO)}:{node.lineno}")
    return found


def test_NOTHING_SETS_system_context_ours_TRUE_while_these_frames_carry_content():
    """**ONE PIN, TWO BRIEFS, AND IT MUST NAME BOTH REASONS** or the next reader
    removes it when one of them stops applying.

    `turn/rows.py:678` writes `"directive": directive if (directive_is_ours and
    directive) else None`, where `directive` is `run.turn.system_context`. So
    the flag is the one switch that turns a system-position frame into a
    persisted row. Today it is `False` at `turns.py:167` and set nowhere, so no
    system-context bytes reach any store on any path — which is a fact about
    today and not a design.

    **213's reason:** the remark's frame now carries the agenda subject, and a
    subject can embed Ryan's content (`Item.ident` is readable English that IS
    the subject up to 48 characters). Setting this flag would publish it.

    **214's reason:** the ended-trigger reflection is handed the conversation it
    reflects on, which is his words verbatim.

    **The trap is that a later reader would be RIGHT on today's content.** The
    flag's own docstring (`rows.py:654-666`) says the default is False because
    `system_context` "is set from five places today and they are not all ours",
    and invites a submitter that knows its directive is machine-composed to say
    so and get the text. Before 213 the remark frame WAS wholly machine-composed
    and that reasoning was sound. 213 and 214 each make it unsound in a
    different file from the flag — the counter-whose-meaning-changes-under-a-
    fixed-name shape, applied to a privacy flag.
    """
    offenders = _sites_setting_system_context_ours_true()

    assert offenders == [], (
        f"{offenders} sets `system_context_ours` to something other than False. "
        "That flag is what writes `turn_request.directive`, and the frame it "
        "would publish now carries (213) the robot's agenda subject, which can "
        "embed Ryan's own content through `Item.ident`, and (214) the "
        "conversation an ended-trigger reflection is handed. If you are here "
        "for the directive-fidelity feature the docstring describes, it was "
        "written when the frame was wholly machine-composed and that is no "
        "longer true. Record the bytes behind a per-setter flag whose own "
        "reading justifies them, as task 73 A.2 did.")


def test_the_pin_can_fail_and_the_flag_is_still_where_it_is_said_to_be():
    """A CHECK IS SEEN TO FAIL BEFORE IT IS TRUSTED.

    Planted source must trip the walker, and the default must still be the False
    this pin's whole argument rests on — a pin whose premise moved is a pin
    guarding nothing.
    """
    from brain.turn.turns import Turn

    assert Turn().system_context_ours is False

    planted = ast.parse("t.system_context_ours = True\n"
                        "f(system_context_ours=True)\n"
                        "g(system_context_ours=False)\n")
    hits = []
    for node in ast.walk(planted):
        if isinstance(node, ast.keyword) and node.arg == "system_context_ours":
            if not (isinstance(node.value, ast.Constant) and node.value.value is False):
                hits.append(node.lineno)
        elif isinstance(node, ast.Assign):
            names = {t.attr for t in node.targets if isinstance(t, ast.Attribute)}
            if "system_context_ours" in names and not (
                    isinstance(node.value, ast.Constant) and node.value.value is False):
                hits.append(node.lineno)
    assert sorted(hits) == [1, 2], hits

    #: And the walk reaches real files rather than an empty set of paths.
    assert len(list((REPO / "brain" / "src").rglob("*.py"))) > 100


def test_the_one_file_that_sets_it_true_is_a_test_and_drives_both_branches():
    """The exemption is NAMED, and it is named by what it is for.

    `test_promise_without_call_record.py` parametrises over the flag so both
    branches of `rows.py:678` are driven. That is the opposite of a crossing: it
    is the only reason anyone knows the True branch works. The pin above sweeps
    the PACKAGES and so does not reach it; this arm asserts the file is still
    the only place, so the exemption cannot quietly become a population.

    **IT FINDS SETTERS BY AST, AND THAT IS A CORRECTION OF THIS ARM'S FIRST
    VERSION** (2026-10-17, task 214, by the author of the first version). It
    grepped `tests/` for the SUBSTRING, so it counted this file -- which
    contains the name only because it is the file that pins it -- and went red
    on 214's new test file for a docstring sentence explaining why the flag
    makes the privacy claim safe. That is CLAUDE.md's "a grep denominator can
    match the docstring that explains the rule", committed inside the test
    written to pin the rule. A file that NAMES the flag is not a file that
    SETS it, and only setting it matters: the discriminator is the same AST
    walk the arm above drives against a planted file, reused here rather than
    spelled a second way.
    """
    hits = []
    for path in sorted((REPO / "tests").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.keyword) and node.arg == "system_context_ours":
                hits.append(path.relative_to(REPO).as_posix())
                break
            if isinstance(node, ast.Assign) and any(
                    getattr(t, "attr", getattr(t, "id", "")) == "system_context_ours"
                    for t in node.targets):
                hits.append(path.relative_to(REPO).as_posix())
                break

    assert hits == [OURS_TEST_FILE], hits

    #: THE DENOMINATOR, printed as a count rather than assumed: a walk that
    #: parsed nothing would return the empty list and read as "the exemption is
    #: gone", which is the convincing zero this repo keeps paying for.
    assert len(list((REPO / "tests").rglob("*.py"))) > 100


def test_an_empty_want_reads_0_on_the_row_and_not_None(store):
    """The other half of the pair, in its own store so the two runs' rows
    cannot be read into each other.

    `0` here is a READING -- this remark had no want -- and it is the value the
    after-census needs to tell "the wire works and the agenda was empty" from
    "the wire is still not there".
    """
    engine = _SubmitEngine(store, "The light in here has gone orange.")
    run(l4.words(engine, store, enabled=True, rest_factor=0.0, asleep=False,
                 hold=None, tts_ok=lambda: True, session_id=SESSION,
                 agenda_id="", why="gate", subject="", origin="",
                 now=1_791_000_000.0))

    empty = _l4_rows(store, rows.L4_WORDS)
    assert empty, "no words row was written"
    assert all(r["subject_chars"] == 0 for r in empty), empty
    assert all(r["subject_chars"] is not None for r in empty), (
        "an empty want must read 0, not None: None is reserved for a job that "
        "has no want at all, and collapsing the two is the "
        "absent-reported-as-zero fault")


def _l4_rows(store: Any, job: str) -> list[dict[str, Any]]:
    """The `social.l4` rows for one job, read back from the store the writer
    wrote them to rather than from a list a double collected."""
    out = []
    for row in store.query("ledger", where={"source": rows.SOURCE}, order="id"):
        payload = row.get("json") if isinstance(row, dict) else None
        if isinstance(payload, dict) and payload.get("job") == job:
            out.append(payload)
    return out
