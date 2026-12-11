"""BRIEF 697c: the rest of the agenda's names (repeats, wonder and connect
lines, and what the loom is shown).

697 B's second sort (bench/697b) left four things, each built here:

(1) A REPEAT REINFORCES. A new line to him whose meaning is near an OPEN
    item's line (707's embedder, bge-small, the vectors made at minting;
    `curiosity.LINE_REPEAT_BAR`, set from a labelled sample of the sort's
    duplicates, bench/697c) reinforces that item (`curiosity.rearm`) and mints
    nothing; the pass row says what it joined. No count caps anything.
(2) EVERY FACULTY THAT NAMES AN AGENDA ITEM NAMES IT TO HIM: an inner-life
    WONDER carries a line to him by 697 B's own rule (`WONDER <question> |
    <line or NONE>`), or stays a thought; a connect's item is named by the
    want it meets, its sentence kept as the why.
(3) THE CHECK ALLOWS A REQUEST: "Can I hear the song?" passes; "Did I call
    it a mouse charger?" is still refused.
(4) THE LOOM SEES THE REPLY: his turn is shown with the robot's own spoken
    reply to it beside it, as the subconscious's HE SAID shows "I said".

NOTHING ALREADY MINTED IS REWRITTEN. DOUBLES ONLY: a real `Store` under
tmp_path, never the live one. Every instant is derived from a row seeded here.
Each arm was seen red on eb329c89a.
"""

from __future__ import annotations

import pytest
from brain.mind_loop import deliver
from brain.mind_loop import inner_life as il
from brain.row_keys import HIS_TURN_SOURCES
from brain.store import Store
from mind.common import MACHINE_HEARD, epoch
from mind.residents import BEAT_VOICE_UNMATCHED as _UNMATCHED  # BRIEF 879 (b)

from mind import agenda, attention, curiosity, loom, preoccupation, residents, reverie
from tests.rules import test_458_attention_reaches_the_gate as t458

SESSION = "reachy"
#: 697 B's sort, its first replayed name and the line it minted again.
HEADPHONES = "Did you find the headphones under the desk?"
HEADPHONES_AGAIN = "Did you ever find those headphones under the desk?"
#: t44928, as the transcriber had it, and the reply the robot gave to it.
HIS_HEARD = "I didn't think you were gonna be ready to go so I went for drugs."
MY_REPLY = ('[EMOTION:thinking] "Ready to go," "drugs" and the mics chewing up names '
            "in the same breath -- that's work bleeding into the room.")


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-697c.db") as handle:
        yield handle


def _turn(store, text: str, *, role: str = "user", source: str | None = "voice",
          run_id: str = "") -> tuple[int, float]:
    row = {"session_id": SESSION, "role": role, "text": text}
    if source is not None:
        row["source"] = source
    if run_id:
        row["run_id"] = run_id
    turn_id = store.append("turns", row, writer="test")
    got = store.query("turns", where={"id": turn_id}, limit=1)[0]
    return int(turn_id), float(epoch(got["ts"]))


def _loom_pass(store, spec=loom.LOOM):
    """His turn, the robot's reply to it, and a moment it marked."""
    tid, at = _turn(store, HIS_HEARD, run_id="r-697c")
    _turn(store, MY_REPLY, role="assistant", source=None, run_id="r-697c")
    marked = residents.admit_moment(store, "He came back to the desk with headphones.",
                                    now=at - 60, source="conversation")
    residents.admit_moment(store, "The headphones are on the desk now.", now=at - 30,
                           source="conversation")
    pass_ = loom.prepare(store, at + 1, spec, session_id=SESSION,
                         his_sources=HIS_TURN_SOURCES)
    assert pass_ is not None
    return pass_, f"t{tid}", f"m{marked}", at + 1


# ------------------------------------------------- (1) a repeat reinforces


def _unit(*xs: float) -> list[float]:
    norm = sum(x * x for x in xs) ** 0.5
    return [x / norm for x in xs]


def test_a_second_headphones_line_joins_the_first(store):
    """697 B's sort: "Did you find the headphones under the desk?" minted, then
    minted again in other words. RED on eb329c89a: the second minted its own
    arm (two rows, the second's name a near-duplicate). MUTATION: skip the
    repeat check (or set the bar over 1) and a second row is minted."""
    pass_, turn, marked, at = _loom_pass(store)
    first = loom.apply(store, at, {
        "realization": "I keep thinking about the headphones Ryan put under the desk.",
        "beat_ids": [turn, marked], "watch_terms": ["headphones"],
        residents.TO_HIM_FIELD: HEADPHONES}, pass_)
    assert first["armed"], first
    #: the vectors the brain hands the pass at minting: this line and every
    #: open item's line (`line_vectors`); near in meaning, far in words.
    pass_.lines = {HEADPHONES: _unit(1.0, 0.1, 0.0), HEADPHONES_AGAIN: _unit(1.0, 0.15, 0.05)}
    later = at + 3600
    second = loom.apply(store, later, {
        "realization": "The drugs line made me wonder what else was said under the desk.",
        "beat_ids": [turn, marked], "watch_terms": ["headphones"],
        residents.TO_HIM_FIELD: HEADPHONES_AGAIN}, pass_)
    assert second["armed"] is None and second["why"] == curiosity.WHY_REPEAT, second
    assert second["repeat_of"] == first["armed"] and second["joined"] == HEADPHONES
    assert second[residents.TO_HIM_FIELD] == HEADPHONES_AGAIN
    assert second["cosine"] >= curiosity.LINE_REPEAT_BAR
    ((key, row),) = residents.read_curiosities(store, prefix=loom.LOOM.prefix)
    assert key == first["armed"] and row["question"] == HEADPHONES  # never rewritten
    assert int(row["times"]) == 2  # reinforced: 707's history counts it


def test_a_line_far_in_meaning_still_mints(store):
    """The bar is a bar: a line under it is a new item."""
    pass_, turn, marked, at = _loom_pass(store)
    loom.apply(store, at, {"realization": "I keep thinking about the headphones.",
                           "beat_ids": [turn, marked], "watch_terms": ["headphones"],
                           residents.TO_HIM_FIELD: HEADPHONES}, pass_)
    other = "Is the desk lamp new?"
    pass_.lines = {HEADPHONES: _unit(1.0, 0.0), other: _unit(0.3, 1.0)}
    got = loom.apply(store, at + 60, {"realization": "A lamp came on at the desk today.",
                                      "beat_ids": [turn, marked], "watch_terms": ["desk"],
                                      residents.TO_HIM_FIELD: other}, pass_)
    assert got["armed"], got
    assert len(residents.read_curiosities(store, prefix=loom.LOOM.prefix)) == 2


def test_the_repeat_bar_is_the_labelled_samples():
    import json
    import pathlib

    bench = pathlib.Path(__file__).resolve().parents[2] / "bench" / "697c" / "bar697c.json"
    assert curiosity.LINE_REPEAT_BAR == json.loads(bench.read_text())["bar"]


@pytest.mark.asyncio
async def test_the_brain_embeds_the_line_and_reads_every_open_items_line_held(store):
    """`line_repeat.line_vectors`: the open rows' lines are held warm by the
    keeper (BRIEF 854, `AgendaLines`); a call embeds only its new line, in one
    embed call, and hands back the held ones beside it."""
    from brain.mind_loop import line_repeat

    curiosity.add(store, HEADPHONES, now=1000.0)
    calls: list[list[str]] = []

    class Gateway:
        async def embed(self, texts, **_kw):
            calls.append(list(texts))
            #: bge-small's width (384), as the held matrix takes.
            return [_unit(1.0, float(len(t) % 7)) + [0.0] * 382 for t in texts]

    held = line_repeat.AgendaLines(store)
    line_repeat.hold(held)
    try:
        await held.keep(Gateway())
        assert calls == [[HEADPHONES]]
        got = await line_repeat.line_vectors(store, Gateway(), [HEADPHONES_AGAIN, "NONE"])
        assert set(got) == {HEADPHONES, HEADPHONES_AGAIN} and calls[-1] == [HEADPHONES_AGAIN]
        again = await line_repeat.line_vectors(store, Gateway(), ["Is the lamp new?"])
        assert calls[-1] == ["Is the lamp new?"] and set(again) == {HEADPHONES,
                                                                    "Is the lamp new?"}
    finally:
        line_repeat._HELD.clear()


# -------------------------------------------- (2) a wonder's line to him


def _apply_wonder(store, line: str):
    #: BRIEF 957: the line ends with what it rests on.
    _r, effects, _p, _t = deliver.parse_output(line + " [rests: guess]\nTHOUGHT done.",
                                               effect_re=deliver.INNER_LIFE_RE)
    _tid, at = _turn(store, "back at the desk")
    return il.apply_effects(store, effects, now=at), at


def test_a_wonders_item_is_named_to_him(store):
    """RED on eb329c89a: the curiosity's question was the WONDER, said of him
    ("Is the dumbbell a thing he keeps at the desk ..."). MUTATION: mint
    `question=text` and the name is the third-person wonder again."""
    wonder = "Is the dumbbell a thing he keeps at the desk, or did he bring it over?"
    line = "Do you keep the dumbbell at the desk?"
    counts, _at = _apply_wonder(store, f"WONDER {wonder} | {line}")
    assert counts["WONDER"] == 1, counts
    ((_key, row),) = residents.read_curiosities(store)
    #: BRIEF 957: the wonder rests on its guess, so its thought is marked.
    assert row["question"] == line and row["thought"] == f"(my guess) {wonder}"


@pytest.mark.parametrize("after", ["NONE", "", "Does he lean back on purpose?",
                                   "Did I misread the chair again?"])
def test_a_wonder_with_no_line_to_him_stays_a_thought(store, after):
    """NONE, no bar, or a line 697 B's check refuses: no curiosity, so no
    agenda item; the wonder is kept as its own reflection."""
    wonder = ("Does he lean back and look at me deliberately, or is the chair just "
              "where the chair goes?")
    text = f"WONDER {wonder}" + (f" | {after}" if after else "")
    counts, _at = _apply_wonder(store, text)
    assert residents.read_curiosities(store) == []
    assert counts[il.WONDER_THOUGHT_COUNT] == 1, counts
    kept = [r["json"] for r in store.query("ledger") if
            isinstance(r.get("json"), dict)
            and r["json"].get("moment") == f"(my guess) {wonder}"]  # BRIEF 957: a guess
    assert kept, "the wonder is kept as the thought it is"


def test_the_frame_asks_a_wonder_for_its_line_to_him():
    text = il.frame()
    assert "WONDER <question> | <" in text
    assert f"at most {residents.TO_HIM_WORDS} words" in text.split("WONDER <question>")[1]


# ------------------------------------------ (2) a connect's want's name


def test_a_connects_item_carries_its_wants_name(store):
    """RED on eb329c89a: the item's name was the connect's sentence ("he
    clarifies the voice is Allison's"). MUTATION: name it by `words` again."""
    event, at = t458.seed(store, "fixture.event")
    met, _ = t458.seed(store, "fixture.met")
    key = curiosity.add(store, t458.QUESTION, now=at)["key"]
    got = attention.connect(store, touches=key, thought=t458.THOUGHT, strength=6.0,
                            event_row=event, met_row=met, now=at, target=t458.ME,
                            name=t458.QUESTION)
    assert got["ok"], got
    (item,) = t458.connect_rows(store)
    #: the decision quotes `event_text` (`moment._want_subject`): the want's name
    assert item["event_text"] == t458.QUESTION
    assert t458.THOUGHT in item["why"]  # the connect's sentence is its why


def test_the_subconscious_names_a_connect_by_the_want_it_met(store):
    """`build_wants` carries each want's own name, and the subconscious hands
    the met want's name to the connect."""
    from brain.mind_loop import subconscious as sc

    at = t458.seed(store, "fixture.want")[1]
    key = curiosity.add(store, t458.QUESTION, now=at)["key"]
    wants = sc.build_wants(store, at)
    (want,) = [w for w in wants if w["ref"] == key and w["id"].startswith("q")]
    assert want["name"] == t458.QUESTION and want["line"] == f"question: {t458.QUESTION}"
    assert sc.want_name({"wants": wants}, want["id"]) == t458.QUESTION
    #: a want carried from before 697c (no `name`) is named by its line's words
    old = {"wants": [{"id": "g1a2b", "line": "goal: learn the kettle (next: read)", "ref": "g"}]}
    assert sc.want_name(old, "g1a2b") == "learn the kettle"


# ---------------------------------------------- (3) a request passes


@pytest.mark.parametrize(("line", "kept"), [
    ("Can I hear the song?", True),
    ("Could I see the guitar when you're done?", True),
    ("May I ask who Allison is?", True),
    ("Will you play me the chorus?", True),
    ("Can you show me the thermos?", True),
    ("Did I call it a mouse charger?", False),
    ("Is my battery the one under the desk?", False),
    ("Am I a sleepy robot?", False),
    ("Can I hear the song my way?", False),
    ("Should I try the curry first?", False),
])
def test_a_request_to_him_passes_and_a_line_about_the_robot_does_not(line, kept):
    """RED on eb329c89a: any first-person word refused the line. MUTATION:
    drop the request phrases and "Can I hear the song?" is refused again."""
    got, why = residents.to_him_line(line)
    assert bool(got) is kept, (got, why)
    if not kept:
        assert why == residents.WHY_TO_HIM_ABOUT_ME


# ------------------------------------------ (4) the loom sees the reply


@pytest.mark.parametrize("spec", [loom.LOOM, reverie.REVERIE])
def test_a_loom_beat_of_his_turn_shows_the_reply_beside_it(store, spec):
    """t44928: his machine-heard line, and the reply that already doubted the
    hearing. RED on eb329c89a: his turn alone. MUTATION: render the beat
    without `reply` and the robot's doubt is gone from the pass."""
    pass_, turn, _marked, _at = _loom_pass(store, spec)
    (line,) = [x for x in pass_.user.splitlines() if x.startswith(f"{turn} ")]
    assert line.startswith(f'{turn} Ryan said {MACHINE_HEARD} [{_UNMATCHED}]: "{HIS_HEARD}"'), line
    assert ' -- I said: "' in line and "the mics chewing up names" in line
    assert "[EMOTION" not in line  # the reply as spoken, tags off
    assert residents.BEATS_ARE in spec.system and "I said" in residents.BEATS_ARE


def test_preoccupation_sees_the_reply_too(store):
    tid, at = _turn(store, HIS_HEARD, run_id="r-po")
    _turn(store, MY_REPLY, role="assistant", source=None, run_id="r-po")
    residents.admit_moment(store, "He came back with headphones.", now=at - 60,
                           source="conversation")
    residents.admit_moment(store, "The headphones are on the desk.", now=at - 30,
                           source="conversation")
    pass_ = preoccupation.prepare(store, at + 1, session_id=SESSION,
                                  his_sources=HIS_TURN_SOURCES)
    assert pass_ is not None and f't{tid} Ryan said {MACHINE_HEARD} [{_UNMATCHED}]: "' in pass_.user
    assert ' -- I said: "' in pass_.user


def test_a_turn_with_no_reply_is_shown_as_before(store):
    tid, at = _turn(store, "the silver one", source="web")
    residents.admit_moment(store, "He showed me the thermos.", now=at - 60,
                           source="conversation")
    residents.admit_moment(store, "The thermos is back.", now=at - 30, source="conversation")
    pass_ = loom.prepare(store, at + 1, loom.LOOM, session_id=SESSION,
                         his_sources=HIS_TURN_SOURCES)
    assert pass_ is not None
    assert f't{tid} Ryan said [{_UNMATCHED}]: "the silver one"' in pass_.user.splitlines()
    assert agenda.load(store, now=at)["items"] == []


def test_the_reply_word_limit_is_the_subconscious_own():
    """BRIEF 956 (a): the subconscious cuts both sides of its talk by one
    character rule (`subconscious.LINE_CHARS`), so the loom keeps its own 30
    words; the `I said:` mark is still one."""
    from brain.mind_loop import subconscious

    assert residents.REPLY_WORDS == 30
    assert residents.I_SAID == subconscious.I_SAID


def test_a_bare_wonder_none_keeps_nothing(store):
    """697c's bench: one pass wrote `WONDER NONE`; it wonders nothing."""
    counts, _at = _apply_wonder(store, "WONDER NONE")
    assert residents.read_curiosities(store) == []
    assert not [r for r in store.query("ledger") if isinstance(r.get("json"), dict)
                and r["json"].get("moment") == "NONE"]
    assert counts["WONDER"] == 1
