"""BRIEF 707: taste comes from what it has spent itself on, and from its opinions.

Ryan, 2026-11-29: "give tastes a new source. What would make sense?" The taste
term of 698's gain read the retired appraiser (decisions 49, 71, 173) and was
1.0, "no source", on every want. Now: (1) a want from a record carries the
record's id and the gate reads its history (`mind.spent`), no text matched;
(2) a want with no record is embedded when it is made and matched to the
nearest opinion by meaning (`brain.mind_loop.want_taste`), never at the gate.

Every store here is a real `Store` under tmp_path. The embedder is a stand-in
with designed geometry (unit vectors), since what is tested is the wiring and
the bar, not bge-small (whose bar is bench/707's).
"""

from __future__ import annotations

import math

import pytest
from brain.console import social_views
from brain.social import moment as moment_mod
from brain.social import rows
from brain.store import Store
from mind.candidates import Candidate
from mind.common import iso, local_date, write_state

from mind import agenda

from .test_698_how_it_feels_scales_how_readily_it_speaks import DAY, _feel
from .test_social_gate import build

WHO = "id:Ryan"
DIM = 384


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-707.db") as handle:
        yield handle


def _unit(*parts: tuple[int, float]) -> list[float]:
    v = [0.0] * DIM
    for i, w in parts:
        v[i] = w
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v]


def _decide(store, cand, *, value_wall: float = DAY):
    now = [1000.0]
    _m, g = build(store, clock=lambda: now[0], seed=None)
    g._wall = lambda: value_wall
    return g, g.decide(cand, episode="e707", present=[WHO])


def _topic_row(store, key: str, *, passes: int, days: int, spikes: int = 0) -> None:
    """A topic (a curiosity row), worked `passes` times over `days` days up to DAY."""
    work = [{"kind": "detail", "pass": f"p{n}", "ts": DAY - (n % days) * 86400.0 - n,
             "chars": 10, "text": "x"} for n in range(passes)]
    first = DAY - (days - 1) * 86400.0 - 60.0
    store.set("state", key, {"json": {
        "question": "what is the thing", "status": "open", "kind": "question",
        "times": 1, "spikes": spikes, "work": work, "first_seen": iso(first),
        "last_seen": iso(DAY - 1.0)}}, writer="test")


def _agenda_want(store, *, origin: str, subject: str, store_key: str = "",
                 value: float = 3.95, **extra):
    item = agenda.Item(subject=subject, origin=origin, target=WHO, store_key=store_key,
                       value_asked=value, family=store_key)
    row = {**item.as_row(now=DAY - 10.0), **extra}
    state = agenda.load(store)
    state["items"] = [*(state.get("items") or ()), row]
    agenda.save(store, state)
    return Candidate(source="agenda", target=WHO, value=value, lowest_rung=rows.RUNG_WORDS,
                     why=origin, meta={"agenda_id": row["id"], "subject": item.subject,
                                       "origin": origin, "store_key": store_key})


# ---------------------------------------- (1) what it has spent itself on


def test_a_want_from_a_much_worked_topic_is_readier_than_one_minted_today(store):
    """Two topics, the same want: one worked on eleven passes over four days
    and spiked six times, one minted today with nothing spent on it yet. The
    gate reads each record's history by its id: the worked one's taste is
    above 1.0 and the new one's neutral (planning's ruling), and the worked
    want clears a floor the new one does not. RED before: taste 1.0 on both ("no source")."""
    _topic_row(store, "curiosity.worked-on", passes=11, days=4, spikes=6)
    _topic_row(store, "curiosity.minted-today", passes=0, days=1)
    _g, worked = _decide(store, _agenda_want(store, origin="topic", subject="curiosity.worked-on",
                                             store_key="curiosity.worked-on", value=3.98))
    _g, new = _decide(store, _agenda_want(store, origin="topic",
                                          subject="curiosity.minted-today",
                                          store_key="curiosity.minted-today", value=3.98))
    assert worked["affect"]["taste_source"] == "record"
    assert worked["affect"]["taste_of"] == "curiosity.worked-on"
    assert worked["affect"]["taste"] > 1.0 == new["affect"]["taste"], (worked, new)
    #: BRIEF 698b: the product scales the value, not the gain.
    assert worked["affect"]["value"] > new["affect"]["value"]
    assert worked["act"] is True and new["act"] is False, (worked, new)


def test_the_mapping_keeps_its_top_and_never_saturates():
    """bench/707's largest spend reads the first build's top; a history a
    thousand times larger stays under 1; every count only ever raises it;
    being left unanswered lowers it."""
    from mind import spent

    top = spent.taste_of_history({"passes": 7, "reinforced": 29, "days": 3})
    assert spent.spent({"passes": 7, "reinforced": 29, "days": 3}) == \
        pytest.approx(spent.SPENT_TOP_SPENT, abs=1e-3)
    assert top == pytest.approx(spent.UNANSWERED_DROP, abs=1e-3)
    huge = spent.taste_of_history({"passes": 10_000, "reinforced": 10_000, "days": 1_000,
                                   "engaged": 1})
    assert 0.9 < huge < 1.0
    base = {"passes": 3, "steps": 0, "reinforced": 2, "days": 2, "engaged": 0}
    for field in ("passes", "steps", "reinforced", "days", "engaged"):
        assert spent.taste_of_history({**base, field: base[field] + 1}) > \
            spent.taste_of_history(base), field
    assert spent.taste_of_history({**base, "engaged": -1}) < spent.taste_of_history(base)


def test_a_goal_and_a_finding_are_read_by_the_goals_id(store):
    """A goal's finding item names its goal by `store_key`; the goal's own
    raise by its id as the subject. Both read the goal's history."""
    from mind import goals, spent

    assert spent.FINDING_KEY_PREFIX == goals.FINDING_KEY_PREFIX
    assert spent.FINDING_GOAL_PREFIX == goals.FINDING_GOAL_PREFIX
    assert spent.record_of({"store_key": goals.finding_key("g1", 2)}) == ("goal", "g1")
    assert spent.record_of({"origin": "goal"}, {"subject": "g1", "origin": "goal"}) == \
        ("goal", "g1")
    #: BRIEF 943 (d): the gate reads the goals' standing row.
    write_state(store, "mind.standing.goals", {"goals": [{
        "id": "g1", "log": [{"at": iso(DAY - 86400.0 * k)} for k in range(4)],
        "steps_done": [{"at": iso(DAY - 3600.0)}]}]}, writer="test")
    _g, d = _decide(store, _agenda_want(store, origin="goal", subject="found it",
                                        store_key=goals.finding_key("g1", 1)))
    assert d["affect"]["taste_source"] == "record"
    assert d["affect"]["taste_of"] == "g1"


# ---------------------------------------- "ryan" matches nothing by itself


def test_ryan_in_a_subject_matches_nothing_by_itself(store):
    """The old matcher (`taste.lookup`, rule 114) matched a subject on a
    shared word: "ryan" took 'being sure before calling ryan that'. Here no
    text is matched at the gate: a topic want is its record's; a want with no
    record and no reading made at its making is `unmeasured` at 1.0, though
    an opinion of the same word is held. RED before: no source of either."""
    write_state(store, "mind.opinions", {"opinions": {
        "being sure before calling ryan that": {
            "target": "being sure before calling Ryan that", "stance": 1.0,
            "evidence": [1, 2, 3]}}}, writer="test")
    _topic_row(store, "curiosity.find-out-if-ryan-plays", passes=2, days=1)
    _g, topic = _decide(store, _agenda_want(store, origin="topic",
                                            subject="curiosity.find-out-if-ryan-plays",
                                            store_key="curiosity.find-out-if-ryan-plays"))
    assert topic["affect"]["taste_source"] == "record"
    _g, remark = _decide(store, _agenda_want(store, origin="ritual", subject="ryan"))
    assert remark["affect"]["taste_source"] == "unmeasured"
    assert remark["affect"]["taste"] == pytest.approx(1.0)


# --------------------------- (2) its opinions, by meaning, made at minting


class _Gateway:
    """A gateway whose embed returns designed vectors by text, and counts."""

    def __init__(self, space):
        self.space, self.calls = space, []

    async def embed(self, texts, **kw):
        self.calls.append(list(texts))
        return [self.space[t] for t in texts]


HEADPHONES = _unit((0, 1.0))
SPACE = {"the headphones": HEADPHONES,
         "puts on headphones": _unit((0, 0.9), (1, math.sqrt(1 - 0.81))),
         "the dark": _unit((2, 1.0)),
         "morning greeting": _unit((0, 0.5), (3, math.sqrt(0.75)))}
OPINIONS = {"opinions": {
    "the headphones": {"target": "the headphones", "stance": -0.7, "evidence": [11]},
    "the dark": {"target": "the dark", "stance": -0.85, "evidence": [12, 13]}}}


@pytest.mark.asyncio
async def test_an_embedding_is_made_at_minting_and_the_gate_makes_no_call(store, monkeypatch):
    """The inner life's tick embeds the opinions once and each new want with
    no record; the gate reads the kept reading and calls no embedder. The
    nearest opinion at or above the bar gives the taste from its stance and
    evidence (-0.7 x 1/2), signed as 5.3 designs it: a dislike LOWERS
    readiness. RED before: no reading is made and the gate's taste is 1.0."""
    from brain.mind_loop import want_taste

    write_state(store, "mind.opinions", OPINIONS, writer="test")
    gateway = _Gateway(SPACE)
    cand = _agenda_want(store, origin="notice", subject="puts on headphones",
                        event_id="7", event_text="puts on headphones")
    first = await want_taste.taste_new(store, gateway, now=DAY)
    assert first["opinions"] == 2 and gateway.calls == [["the headphones", "the dark"]]
    second = await want_taste.taste_new(store, gateway, now=DAY)
    assert second["tasted"] == 1 and gateway.calls[-1] == ["puts on headphones"]
    again = await want_taste.taste_new(store, gateway, now=DAY)
    assert again["tasted"] == 0 and len(gateway.calls) == 2

    from brain.gateway import embed as embed_mod

    def refuse(*_a, **_k):
        raise AssertionError("the gate embedded")

    for cls in (embed_mod.BgeSmallEmbedder, embed_mod.HashEmbedder):
        monkeypatch.setattr(cls, "encode", refuse)
    _g, d = _decide(store, cand)
    terms = d["affect"]
    assert terms["taste_source"] == "opinion" and terms["taste_of"] == "the headphones"
    assert terms["taste_similarity"] == pytest.approx(0.9, abs=1e-3)
    assert terms["taste"] == pytest.approx(1.0 + 0.5 * 0.4 * (-0.7 * 0.5))
    assert terms["taste"] < 1.0


def test_a_notice_is_tasted_from_the_vector_it_was_measured_with(store):
    """A notice's EVENT vector is its subject's: the reading is kept at its
    offer, before the opening it writes."""
    from brain.mind_loop import notice, want_taste

    write_state(store, "mind.opinions", OPINIONS, writer="test")
    want_taste.remember(store, [("the headphones", "the headphones"), ("the dark", "the dark")],
                        [SPACE["the headphones"], SPACE["the dark"]])
    row = notice.offer_notice(store, {"ledger_id": 5, "id": "s5", "text": "puts on headphones"},
                              vectors=[SPACE["puts on headphones"]], now=DAY)
    assert row["outcome"] == notice.OUTCOME_ITEM, row
    from mind import spent

    got = spent.reading_of(store.get("state", spent.STATE)["json"], row["agenda_ref"])
    assert got["source"] == "opinion" and got["of"] == "the headphones"


# --------------------------------------- no source is 1.0 and says none


def test_a_want_with_no_source_is_one_and_says_none(store):
    """A want with neither a record nor a reading (the mull, a bare
    candidate) is 1.0 and says `none`; a want whose nearest opinion is under
    the bar is `none` too; `no source` is now a fault (a record the want
    names that cannot be read). RED before: "no source" on every want."""
    bare = Candidate(source="mull", target=WHO, value=3.95, lowest_rung=rows.RUNG_WORDS,
                     why="mull")
    _g, d = _decide(store, bare)
    assert d["affect"]["taste"] == pytest.approx(1.0)
    assert d["affect"]["taste_source"] == "none"
    from mind import spent

    held = {"the dark": OPINIONS["opinions"]["the dark"]}
    assert spent.opinion_reading(("the dark", spent.OPINION_BAR - 0.01), held)["source"] \
        == "none"
    assert spent.opinion_reading(("the dark", spent.OPINION_BAR), held)["source"] == "opinion"
    _g, gone = _decide(store, _agenda_want(store, origin="topic", subject="curiosity.gone",
                                           store_key="curiosity.gone"))
    assert gone["affect"]["taste_source"] == "no source"
    assert gone["affect"]["taste"] == pytest.approx(1.0)


def test_the_row_and_speaking_up_show_the_taste_and_where_it_came_from(store):
    _feel(store, readiness=0.2)
    _topic_row(store, "curiosity.worked-on", passes=11, days=4, spikes=6)
    cand = _agenda_want(store, origin="topic", subject="curiosity.worked-on",
                        store_key="curiosity.worked-on", value=9.0)
    _g, d = _decide(store, cand)
    choice = moment_mod.choice_of(cand, d)
    assert choice["affect"]["taste_of"] == "curiosity.worked-on"
    _standing, sentence = social_views.decision_sentence(
        "social.initiate", {"event": "social.initiate", "opening": "social.opening",
                            "decided": 1, "chosen": choice})
    taste = d["affect"]["taste"]
    assert f"taste {taste:.2f} (record curiosity.worked-on)" in sentence, sentence


def test_the_days_are_the_robots_days():
    """A history's days are local days (`mind.common.local_date`), as the
    rest of the mind counts them."""
    from mind import spent

    row = {"work": [{"pass": "a", "ts": DAY}, {"pass": "b", "ts": DAY + 86400.0}]}
    assert spent.curiosity_history(row)["days"] == len({local_date(DAY),
                                                        local_date(DAY + 86400.0)})

# ------------------- planning's ruling: spend only raises; unanswered lowers


def test_a_record_with_no_history_reads_neutral():
    """Planning's ruling on 707: a record with no history (the live all-zero
    curiosity, 'curiosity whether i believe in you...': no passes, steps or
    reinforcements, one day, never raised) is neutral, x1.0. RED on the first
    build, which read it -0.73 (the population's middle was 1.0)."""
    from mind import spent

    zero = {"passes": 0, "steps": 0, "reinforced": 0, "days": 1, "engaged": 0}
    assert spent.taste_of_history(zero) == 0.0
    assert spent.taste_of_history({}) == 0.0
    row = {"question": "whether i believe in you was said about me", "times": 1,
           "work": [], "first_seen": iso(DAY)}
    assert spent.taste_of_history(spent.curiosity_history(row)) == 0.0


def test_spend_only_raises_and_unanswered_is_the_only_way_below_neutral():
    """Every count raises the taste from 0 and none lowers it below; left
    unanswered (-1) takes it below neutral, by `UNANSWERED_DROP` at most.
    RED on the first build: a record worked four passes over three days and
    reinforced five times, left unanswered, read ABOVE neutral there."""
    from mind import spent

    worked = {"passes": 4, "steps": 0, "reinforced": 5, "days": 3, "engaged": 0}
    assert spent.taste_of_history(worked) > 0.0
    assert spent.taste_of_history({**worked, "engaged": -1}) < 0.0
    for field in ("passes", "steps", "reinforced", "days"):
        assert spent.taste_of_history({field: 3, "days": 3 if field == "days" else 1}) >= 0.0
    assert spent.taste_of_history({"engaged": -1}) == pytest.approx(-spent.UNANSWERED_DROP)
    huge = {"passes": 10_000, "reinforced": 10_000, "days": 1_000}
    assert -spent.UNANSWERED_DROP < spent.taste_of_history({**huge, "engaged": -1}) \
        < spent.taste_of_history(huge)
