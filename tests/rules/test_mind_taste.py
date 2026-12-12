"""Taste's rules: one store, four sources, a confidence gate on the way out.

`docs/rules/mind-affect.md` section 4 (rules 107-125). Rule ids are in each
docstring as `[rules N, M]`.
"""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import pytest
from brain.mind_loop.loop import MindConfig
from brain.store import Store
from mind.taste import Verdict

from mind import taste

TZ = ZoneInfo("America/Vancouver")
DAY = 86400.0


def at(hour: int, *, day: int = 7) -> float:
    return _dt.datetime(2026, 9, day, hour, tzinfo=TZ).timestamp()


NOW = at(12)


@pytest.fixture()
def store(tmp_path):
    #: NOT `hexapod.db`: gx10-2 has no brain store and must never hold a file
    #: by that name, so the test DB is named for the suite (task 306; the same
    #: correction `tests/rules/test_taste_verdicts.py` already carried).
    with Store.open(tmp_path / "mind-taste-rules.db") as handle:
        yield handle


#: TASK 306: the miner scans `role='assistant' AND session_id=<live> AND
#: speech_outcome='spoken' AND spoken_ms>0`, so a turn seeded for it must be
#: VOICED. The voicing is applied by calling the production writer
#: `Store.set_speech_outcome` -- the voice gateway's own call at `audio.end` --
#: and the session is `MindConfig`'s default, read off the class rather than
#: spelled here.
SESSION = MindConfig().session_id


def seed_voiced(store, text: str, *, session_id: str = SESSION) -> int:
    turn_id = store.append(
        "turns", {"session_id": session_id, "role": "assistant", "text": text},
        writer="test")
    store.set_speech_outcome(turn_id, outcome=taste.VOICED_OUTCOME, spoken_ms=1_200,
                             chunks=3, writer="test")
    return turn_id


def day_index(date: str) -> float:
    return _dt.date.fromisoformat(date).toordinal()


# ------------------------------------------------------------- constants


def test_four_sources_not_six():
    """[rule 107] `tick` and `seed` have no live writer (discrepancy 7).

    "A writer for taste sources `seed` and `tick`" is in the extraction's "Not
    found" list, so the port ships `SRC_CONF` with four keys.
    """
    assert taste.SRC_CONF == {"verdict": 0.6, "opinion": 0.7, "episode": 0.3, "distill": 0.4}
    assert taste.EARNED == frozenset({"verdict", "opinion", "episode", "distill"})
    assert "tick" not in taste.SRC_CONF and "seed" not in taste.SRC_CONF


def test_constants():
    """[rules 109, 110, 112, 114, 116, 117, 118, 120, 122, 123, 124] the numbers."""
    assert taste.CHARGE_STEP == {"verdict": 0.5, "opinion": 0.5, "episode": 0.34, "distill": 0.5}
    assert taste.CHARGE_STEP_UNKNOWN == 0.04
    assert (taste.CHARGE_HL_D, taste.EVIDENCE_MAX) == (21, 8)
    assert (taste.TAU_POS, taste.TAU_NEG) == (0.35, 0.55)
    assert taste.MATCH_WORD_MIN == 4
    assert (taste.K_CONCEPT, taste.CONCEPT_RECEIPTS_MAX) == (0.15, 12)
    assert (taste.CONCEPT_RECOG_FLOOR, taste.CONCEPT_CANDIDATES_K) == (0.25, 3)
    assert (taste.CONCEPT_HL_D, taste.CONCEPT_PRUNE_FLOOR, taste.CONCEPT_PRUNE_DAYS) == (
        21, 0.05, 60,
    )
    assert (taste.LINE_MIN_ABS_CHARGE, taste.TASTE_BLOCK_MAX, taste.CONCEPT_BLOCK_MAX) == (
        0.1, 5, 4,
    )
    assert (taste.VERDICT_BATCH, taste.VERDICT_MIN_CHARS) == (50, 4)
    assert taste.VERDICT_CANDIDATES == 40
    assert taste.VERDICT_MAG == 0.7


# ----------------------------------------------------------------- note


def test_confidence_ratchets_for_earned_sources():
    """[rule 108] `conf = min(1, conf + rate*(1 - conf))`, per earned source.

    The M1 guard the docstring quotes -- "furniture can never ratchet past
    tau_pos no matter how many times it's seen" -- was about the *set-once
    floors* `tick` and `seed`, which the port drops with their sources
    (discrepancy 7). What survives is the ratchet's shape: an episode's 0.3
    rate takes a fraction of what is left each time, so two episodes cannot
    clear `TAU_NEG` and three can.
    """
    state = taste.empty_state()
    for count in (1, 2, 3):
        taste.note(state, "teapot", "object", -0.5, "episode", now=NOW)
        assert state["targets"]["teapot"]["conf"] == pytest.approx(1 - 0.7 ** count)
    assert 1 - 0.7 ** 2 < taste.TAU_NEG <= 1 - 0.7 ** 3


def test_charge_steps_by_source():
    """[rule 109] "a voiced verdict / opinion moves the feeling decisively"."""
    for source, step in taste.CHARGE_STEP.items():
        state = taste.empty_state()
        taste.note(state, "kettle", "object", 1.0, source, now=NOW)
        assert state["targets"]["kettle"]["charge"] == pytest.approx(step)
    unknown = taste.empty_state()
    taste.note(unknown, "kettle", "object", 1.0, "somethingelse", now=NOW)
    assert unknown["targets"]["kettle"]["charge"] == pytest.approx(taste.CHARGE_STEP_UNKNOWN)


def test_charge_decays_before_it_steps():
    """[rule 110] "use-it-or-lose-it + EMA": three weeks halves it first."""
    state = taste.empty_state()
    taste.note(state, "kettle", "object", 1.0, "verdict", now=NOW)
    assert state["targets"]["kettle"]["charge"] == pytest.approx(0.5)
    taste.note(state, "kettle", "object", 0.0, "verdict", now=NOW + 21 * DAY)
    assert state["targets"]["kettle"]["charge"] == pytest.approx(0.25 + 0.5 * (0.0 - 0.25))


def test_evidence_is_the_last_eight_deduped():
    """[rule 110] "a resurfaced id mustn't fill the 8-slot receipt buffer"."""
    state = taste.empty_state()
    for turn in range(12):
        taste.note(state, "kettle", "object", 1.0, "verdict", now=NOW, turn_id=turn)
    taste.note(state, "kettle", "object", 1.0, "verdict", now=NOW, turn_id=5)
    evidence = state["targets"]["kettle"]["evidence"]
    assert len(evidence) == taste.EVIDENCE_MAX
    assert evidence[-1] == 5
    assert evidence.count(5) == 1


def test_src_keeps_the_highest_confidence_class():
    """[rule 110] `src` is the strongest source that ever wrote the row."""
    state = taste.empty_state()
    taste.note(state, "kettle", "object", 1.0, "opinion", now=NOW)
    taste.note(state, "kettle", "object", 1.0, "episode", now=NOW)
    assert state["targets"]["kettle"]["src"] == "opinion"
    assert state["targets"]["kettle"]["n"] == 2


# ----------------------------------------------------------- the gate


@pytest.mark.parametrize(
    ("charge", "conf", "gated"),
    [
        (0.8, 0.35, 0.8), (0.8, 0.34, 0.0),
        (-0.8, 0.55, -0.8), (-0.8, 0.54, 0.0), (-0.8, 0.4, 0.0),
        (0.0, 0.0, 0.0),
    ],
)
def test_gate_asymmetry(charge, conf, gated):
    """[rule 112] "negatives need more confidence to suppress -- Decision 3"."""
    assert taste.gated({"charge": charge, "conf": conf}) == gated


def test_resolve_takes_the_strongest_gated_match():
    """[rule 113] "a high-charge but low-conf furniture row can't SHADOW a real
    interest of the same name"."""
    state = taste.empty_state()
    state["targets"] = {
        "the smile": {"charge": 0.9, "conf": 0.1, "kind": "music"},   # ungated
        "smile": {"charge": 0.4, "conf": 0.6, "kind": "topic"},       # gated
    }
    assert taste.resolve_state(state, "the smile") == pytest.approx(0.4)
    assert taste.resolve_state(state, "nothing at all") == 0.0


def test_resolve_never_matches_a_concept():
    """[rules 113, 116] concepts are their own channel."""
    state = taste.empty_state()
    taste.note_concept(state, "quiet mornings", now_date="2026-09-01", felt=0.9,
                       moment_id=1, label="quiet mornings")
    assert taste.resolve_state(state, "quiet mornings") == 0.0


@pytest.mark.parametrize(
    ("key", "row_key", "keywords", "matched"),
    [
        ("the smile wall of eyes", "the smile", (), True),     # containment
        ("smile", "the smile", (), True),
        ("wall of eyes", "the smile", ("wall of eyes",), True),  # a keyword
        ("eyes on the wall", "the smile", ("wall",), True),      # a >=4 letter word
        ("tea", "teapot", (), True),                             # containment either way
        ("the cat", "teapot", (), False),
    ],
)
def test_matches(key, row_key, keywords, matched):
    """[rule 114] containment either way, or a whole word of four or more."""
    assert taste.matches(key, row_key, {"keywords": list(keywords)}) is matched


def test_lookup_prefers_gated_then_magnitude():
    """[rule 115] gated matches first; among those, the largest |charge|."""
    state = taste.empty_state()
    state["targets"] = {
        "kettle": {"charge": 0.9, "conf": 0.1},
        "kettle stand": {"charge": 0.4, "conf": 0.6},
    }
    assert taste.lookup(state, "kettle")[0] == "kettle stand"
    state["targets"]["kettle stand"]["conf"] = 0.1
    assert taste.lookup(state, "kettle")[0] == "kettle"   # nothing gated: all rows
    assert taste.lookup(state, "zzz") is None


# ------------------------------------------------------------- concepts


def test_concept_confidence_counts_nights():
    """[rule 116] "2->0.30 (<tau_pos), 3->0.45 (>=tau_pos, first to clear, D3)"."""
    state = taste.empty_state()
    for index, date in enumerate(("2026-09-01", "2026-09-02", "2026-09-03")):
        taste.note_concept(state, "quiet mornings", now_date=date, felt=0.6, moment_id=index)
    row = state["targets"]["concept::quiet mornings"]
    assert row["conf"] == pytest.approx(0.45)
    assert row["charge"] == pytest.approx(0.6)
    assert row["nights"] == ["2026-09-01", "2026-09-02", "2026-09-03"]
    taste.note_concept(state, "quiet mornings", now_date="2026-09-03", felt=0.6, moment_id=2)
    assert len(state["targets"]["concept::quiet mornings"]["receipts"]) == 3   # deduped


def test_concept_receipts_are_the_last_twelve():
    """[rule 116] charge is the mean felt of the last twelve receipts."""
    state = taste.empty_state()
    for index in range(15):
        taste.note_concept(state, "walks", now_date="2026-09-01", felt=1.0 if index >= 3 else -1.0,
                           moment_id=index)
    row = state["targets"]["concept::walks"]
    assert len(row["receipts"]) == 12
    assert row["charge"] == pytest.approx(1.0)


def test_concept_candidates_floor_and_k():
    """[rule 117] "data before effect": conf >= 0.25, top three by confidence."""
    state = taste.empty_state()
    for name, nights in (("a", 1), ("b", 2), ("c", 3), ("d", 4)):
        for night in range(nights):
            taste.note_concept(state, name, now_date=f"2026-09-0{night + 1}", felt=0.5,
                               moment_id=f"{name}{night}")
    assert taste.concept_candidates(state) == ["d", "c", "b"]   # "a" is 0.15, under the floor


def test_339_the_appraisers_candidates_drop_a_row_that_names_nothing():
    """TASK 339, the predicate's THIRD caller, on a reading and not a symmetry.

    Over the live state at 339's publish `concept_candidates` returned
    `['that', 'being talked to', 'the whole thing']`, so the briefing's KINDS
    block (`brain/mind_loop/brief.py:_kinds_block`) was offering the appraiser
    the PRONOUN as the first kind of moment the robot feels. The brief names
    the Self block's renderer; leaving this one would be the hole where the
    behaviour used to sit, and it is the same rule about the same rows.
    """
    state = taste.empty_state()
    for name in ("that", "coffee"):
        for night in range(3):
            taste.note_concept(state, name, now_date=f"2026-09-0{night + 1}", felt=0.5,
                               moment_id=f"{name}{night}", label=name)
    #: Both rows are over rule 117's floor and NEITHER is deleted.
    assert state["targets"][taste.CONCEPT_PREFIX + "that"]["conf"] >= taste.CONCEPT_RECOG_FLOOR
    assert taste.concept_candidates(state) == ["coffee"]


def test_concept_decay_and_prune():
    """[rule 118] "the self stops asserting a feeling it no longer lives"."""
    state = taste.empty_state()
    taste.note_concept(state, "walks", now_date="2026-01-01", felt=1.0, moment_id=1)
    taste.decay_and_prune_concepts(state, "2026-01-22", day_index=day_index)
    row = state["targets"]["concept::walks"]
    assert row["charge"] == pytest.approx(0.5)
    assert row["conf"] == pytest.approx(0.15)          # confidence untouched
    taste.decay_and_prune_concepts(state, "2026-05-01", day_index=day_index)
    assert "concept::walks" not in state["targets"]    # under 0.05 and 60 days stale


def test_standing_and_theme_channels():
    """[rule 119] "a negative standing disposition never directs a 'go do' wake"."""
    state = taste.empty_state()
    for date in ("2026-09-01", "2026-09-02", "2026-09-03", "2026-09-04"):
        taste.note_concept(state, "making things", now_date=date, felt=0.8, moment_id=date,
                           concept_class="standing", label="making things")
        taste.note_concept(state, "being rushed", now_date=date, felt=-0.9, moment_id="r" + date,
                           concept_class="standing", label="being rushed")
        taste.note_concept(state, "long evenings", now_date=date, felt=0.7, moment_id="t" + date,
                           concept_class="theme", label="long evenings")
    assert taste.top_standing(state) == "making things"
    assert taste.gated_themes(state) == ["long evenings"]
    assert taste.resolve_concept(state, "making things") == pytest.approx(0.8)


# ---------------------------------------------------------------- lines


def test_self_block_lines():
    """[rule 120] likes first, dislikes fill the remainder, both precomputed."""
    state = taste.empty_state()
    for index in range(6):
        taste.note(state, f"like{index}", "topic", 1.0, "verdict", now=NOW)
    taste.note(state, "dislike", "topic", -1.0, "opinion", now=NOW)
    taste.note(state, "dislike", "topic", -1.0, "opinion", now=NOW)   # conf past TAU_NEG
    line = state["line"]
    assert line.startswith("Taste: you're drawn to ")
    assert len(line.split("you're drawn to ")[1].split(" · ")[0].split(", ")) == 5
    assert "you're cool on" not in line     # the likes used the whole budget


def test_dislikes_fill_the_remaining_budget():
    """[rule 120] "TRUNCATE before guarding ... so a 0-budget neg slice can't
    ship a dangling 'uneasy in: '"."""
    state = taste.empty_state()
    taste.note(state, "tea", "topic", 1.0, "verdict", now=NOW)
    for _ in range(3):
        taste.note(state, "wall clock", "object", -1.0, "opinion", now=NOW)
    assert state["line"] == "Taste: you're drawn to tea · you're cool on wall clock"


def test_concept_line():
    """[rule 120] the concept line, and its four-slot budget."""
    state = taste.empty_state()
    for date in ("2026-09-01", "2026-09-02", "2026-09-03"):
        taste.note_concept(state, "quiet mornings", now_date=date, felt=0.8, moment_id=date,
                           label="quiet mornings")
    assert state["concept_line"] == (
        "Kinds of moments you've come to feel — drawn to: quiet mornings"
    )


def test_lines_are_empty_when_nothing_is_gated():
    """[rule 120] a low-confidence store says nothing at all."""
    state = taste.empty_state()
    taste.note(state, "teapot", "object", 1.0, "episode", now=NOW)
    assert state["targets"]["teapot"]["conf"] < taste.TAU_POS
    assert state["line"] == ""
    assert state["concept_line"] == ""


# -------------------------------------------------------- verdict miner


@pytest.mark.parametrize(
    ("turn", "expected"),
    [
        ({"text": "I love this teapot"}, "I love this teapot"),
        ({"text": "[EMOTION:happy] hi [LOOK:left]"}, None),                   # under four chars
        ({"text": "[EMOTION:happy] I love this teapot"}, "I love this teapot"),
        ({"text": "SAY: I love this teapot"}, "I love this teapot"),
        ({"text": "STAY_SILENT"}, None),
        ({"text": None}, None),
        ({}, None),
        #: TASK 306: a `meta` key cannot reach here from a store query, and if
        #: a future caller hands one in it is IGNORED rather than preferred.
        #: These four used to be the `meta` branches' arms; they are kept,
        #: inverted, so the removal is pinned and not merely absent.
        ({"text": "I love this teapot", "meta": {"spoken": "SOMETHING ELSE"}},
         "I love this teapot"),
        ({"text": "I love this teapot", "meta": {"spoken": ""}}, "I love this teapot"),
        ({"text": "I love this teapot", "meta": {"was_silent": True}}, "I love this teapot"),
        ({"text": "hi", "meta": {"spoken": "I love this teapot"}}, None),  # still under four
    ],
)
def test_spoken_text(turn, expected):
    """[rule 122, TASK 306] the `text` column after the tag and control strip.

    `turns` has fifteen columns and none is `meta` (`bench/306/schema_probe.py`
    on this box; results 300 section 12.1 on the live store), so the branches
    that preferred `meta["spoken"]` and skipped a `meta["was_silent"]` turn were
    unreachable over a store query and rule 122's "reads VOICED speech ONLY"
    rested on nothing. Voicing is the SCAN's predicate now
    (`taste.voiced_where`), tested in `tests/rules/test_taste_verdicts.py`.
    """
    assert taste.spoken_text(turn) == expected


def test_candidates_are_constrained():
    """[rule 123] "a CONSTRAINED target resolver" (M3): room plus taste labels."""
    state = taste.empty_state()
    taste.note(state, "teapot", "object", 1.0, "verdict", now=NOW)
    taste.note(state, "ryan", "person", 1.0, "opinion", now=NOW)
    candidates = taste.verdict_candidates(["kettle", "teapot"], state)
    assert candidates[:2] == ["kettle", "teapot"]
    assert "ryan" not in candidates
    assert len(taste.verdict_candidates([f"o{i}" for i in range(60)], state)) == 40


@pytest.mark.parametrize(
    ("verdict", "primed", "accepted"),
    [
        (Verdict("teapot", 1, True), (), True),
        (Verdict("teapot", -1, True), (), True),
        (Verdict(None, 1, True), (), False),
        (Verdict("teapot", 0, True), (), False),
        (Verdict("teapot", 1, False), (), False),
        (Verdict("teapot", 1, True), ("teapot",), False),          # S2 self-prime guard
        (Verdict("ryan", 1, True, kind="person"), (), False),      # M4: never a person
        #: TASK 314: a target OUTSIDE the candidate list is now ACCEPTED -- the
        #: row above this one was `False` until 314 and is the whole change
        #: (results 306 part 8: the lines that voice a verdict and the lines
        #: that mention a candidate are almost disjoint sets).
        (Verdict("being the one who knows", 1, True), (), True),
        #: What "non-empty that `slug`s to something" excludes.
        (Verdict("   ", 1, True), (), False),
        (Verdict("...", 1, True), (), False),
        #: TASK 339, ON RYAN'S OWN REPORT of the Self line "Kinds of moments
        #: you've come to feel - drawn to: coffee, that, it": "'that' and 'it'
        #: seem like things that shouldn't have made it there". 314 removed the
        #: candidate constraint and left NOTHING between the classifier's
        #: phrase and a taste row, so when the engine answers with the pronoun
        #: the robot used ("I love that") the pronoun is minted. A target made
        #: ENTIRELY of function words names nothing. These five rows all read
        #: True on the pre-339 `accept_verdict`.
        (Verdict("that", 1, True), (), False),
        (Verdict("it", 1, True), (), False),
        (Verdict("this one", 1, True), (), False),
        (Verdict("something", -1, True), (), False),
        (Verdict("the thing", 1, True), (), False),
        #: AND THE GUARD AGAINST AN OVER-EAGER FILTER, which is the half of
        #: 339 that keeps it a fix rather than a mute. The test is "NO CONTENT
        #: WORD LEFT", not "begins with a function word": a demonstrative in
        #: front of a noun still names the noun, and a phrase whose content
        #: words are not nouns in isolation is still a subject.
        (Verdict("coffee", 1, True), (), True),
        (Verdict("that smell", 1, True), (), True),
        (Verdict("the quiet after he leaves", -1, True), (), True),
    ],
)
def test_accept_verdict(verdict, primed, accepted):
    """[rule 124] every reason a classified verdict is dropped."""
    assert taste.accept_verdict(verdict, primed=primed) is accepted


def test_339_the_empty_words_are_a_closed_named_set_and_one_predicate():
    """TASK 339 clause 1: a SMALL NAMED SET in `mind.taste`, and never a
    part-of-speech library.

    A tagger would be a dependency in a package whose `pyproject.toml`
    declares `dependencies = []`, and its verdict on "the quiet after he
    leaves" is not something this tree could pin. So the set is closed and
    small, and a word joins it when an ARM requires it -- `thing` is here
    because `the thing` is one of the brief's five refusals.

    ONE IMPLEMENTATION, TWO CALLERS: `accept_verdict` refuses the mint and
    `concept_line` refuses the render, both through `has_content_word`, so the
    two can never disagree about what names nothing.
    """
    assert {"it", "that", "this", "these", "those", "they", "them", "one",
            "something", "anything", "everything", "nothing", "here", "there",
            "what", "which", "a", "an", "the", "thing"} <= taste.EMPTY_WORDS
    assert "coffee" not in taste.EMPTY_WORDS
    assert "smell" not in taste.EMPTY_WORDS
    assert "quiet" not in taste.EMPTY_WORDS
    #: The predicate reads the SLUG, so case and punctuation cannot carry a
    #: pronoun past it, and the empty phrase answers the same way the dropped
    #: `slug`s-to-nothing branch used to.
    assert taste.has_content_word("That!") is False
    assert taste.has_content_word("  ") is False
    assert taste.has_content_word(None) is False
    assert taste.has_content_word("THAT SMELL") is True


def test_339_the_concept_line_does_not_render_a_row_that_names_nothing():
    """TASK 339 clause 3: the Self block's renderer applies the SAME test, so
    the rows ALREADY MINTED stop rendering at the next tick with nothing
    deleted -- clause 4 leaves them to rule 118's own decay.

    This is Ryan's line reproduced: three nights of `coffee` and three of
    `that` is exactly the store he read, and the pre-339 renderer prints both.
    """
    state = taste.empty_state()
    for date in ("2026-09-21", "2026-09-29", "2026-10-20"):
        taste.note_concept(state, "coffee", now_date=date, felt=0.7,
                           moment_id=f"coffee-{date}", label="coffee")
        taste.note_concept(state, "that", now_date=date, felt=0.7,
                           moment_id=f"that-{date}", label="that")
    #: BOTH ROWS ARE STILL THERE AND BOTH ARE STILL GATED. This is a renderer
    #: arm, not a deletion arm: a reader of the store still finds the stray
    #: row, and the self simply stops asserting it.
    stray = state["targets"][taste.CONCEPT_PREFIX + "that"]
    assert taste.gated(stray) > 0
    assert state["concept_line"] == (
        "Kinds of moments you've come to feel — drawn to: coffee")


def test_miner_mints_and_advances_the_cursor(store):
    """[rules 122, 124, 125] the scan, the shadow ledger, and the cursor."""
    for text in ("I really love this teapot", "the wall clock is awful"):
        seed_voiced(store, text)
    store.append("turns", {"session_id": SESSION, "role": "user", "text": "hm"},
                 writer="test")

    def classify(text, candidates):
        if "teapot" in text:
            return Verdict("teapot", 1, True)
        return Verdict("wall clock", -1, True)

    summary = taste.tick(store, NOW, session_id=SESSION, classify=classify,
                         objects=["teapot", "wall clock"])
    assert summary["minted"] == 2
    assert summary["cursor"] == 2
    #: BRIEF 947b: each mint also writes its `taste.occasion` row.
    shadow = [r for r in store.query("ledger", where={"source": "taste"})
              if r["json"]["event"] == "verdict_shadow"]
    assert len(shadow) == 2
    assert shadow[0]["json"]["event"] == "verdict_shadow"
    assert shadow[0]["json"]["minted"] is True
    targets = store.get("state", "mind.taste")["json"]["targets"]
    assert targets["teapot"]["charge"] == pytest.approx(0.5 * taste.VERDICT_MAG)
    assert targets["wall clock"]["charge"] == pytest.approx(-0.5 * taste.VERDICT_MAG)
    assert taste.read_cursor(store) == 2


def test_a_failed_classify_does_not_advance_the_cursor(store):
    """[rule 125] "classify failed (LAN down) -- DON'T advance past it"."""
    for text in ("first line here", "second line here"):
        seed_voiced(store, text)

    calls = {"n": 0}

    def classify(text, candidates):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("LAN down")
        return Verdict("teapot", 1, True)

    summary = taste.tick(store, NOW, session_id=SESSION, classify=classify,
                         objects=["teapot"])
    assert summary["cursor"] == 1
    assert taste.read_cursor(store) == 1


def test_a_dry_run_never_advances_the_cursor(store):
    """[rule 125] no classifier is a dry run: it writes nothing."""
    seed_voiced(store, "a line")
    summary = taste.tick(store, NOW, session_id=SESSION)
    #: TASK 300 added `opinions` -- a minted verdict is also an opinion -- and
    #: the dry run mints neither, so the key is 0 and not absent: a reader
    #: counting opinions must not have to tell "none minted" from "this
    #: version does not mint".
    assert summary == {"scanned": 0, "minted": 0, "dropped": 0, "cursor": 0,
                       #: TASK 314: `concepts` is 0 and not absent, for the
                       #: same reason `opinions` is -- a reader counting the
                       #: concept half must not have to tell "none" from
                       #: "this version does not route there".
                       "classified": False, "opinions": 0, "concepts": 0}
    assert store.query("ledger", where={"source": "taste"}) == []


def test_store_round_trip(store):
    """[rule 113] `resolve` against the `state` row is what mood calls."""
    taste.note_store(store, "The Smile", "music", 1.0, "verdict", now=NOW)
    assert taste.resolve(store, "the smile — wall of eyes") == pytest.approx(0.5)
    assert store.get("state", "mind.taste")["writer"] == "mind.taste"


def test_taste_has_no_nightly_half_the_concepts_faculty_owns_rule_118(store):
    """[rule 118] the concept decay and prune runs as the `concepts` faculty.

    Task 20 Part B.1: the rule is "nightly ... from the becoming digest", and
    becoming is what holds the digest -- `becoming.nightly_concepts` calls
    `taste.decay_and_prune_concepts` with the target date. The task 15 stub that
    raised here is gone; the function it would have called is still taste's.
    """
    from mind import faculties

    assert not hasattr(taste, "nightly")
    assert hasattr(taste, "decay_and_prune_concepts")
    assert "concepts" in faculties.ORDER
