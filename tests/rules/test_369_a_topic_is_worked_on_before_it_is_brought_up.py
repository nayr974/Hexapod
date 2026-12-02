"""BRIEF 369: a topic is worked on before it is brought up.

`personality.md` 3.4, 4.1 and 4.3, on Ryan's decision 142: "these topics should
flow through the curiosity or other systems, where the robot can refine and
reflect on a topic ... Or at least the robot is not pushed towards the refined
topics?" -- with the bar he confirmed: two pieces of work.

THE FIXTURES ARE LIVE-SHAPED. The rows and lines below were read READ-ONLY off
gx10-1's store on 2026-11-05 (`file:...hexapod.db?mode=ro`): one open loom
curiosity row, the DETAIL line a real pass wrote about it and had dropped as
`detail_no_such_curiosity`, the six consent arms loom and reverie armed over the
Samsung story, and the twenty inner-life IDEA lines behind Atlas Sound's raises.
Every stamp is DERIVED from `NOW`, which is the clock at collection, never a
date literal; the rows carry their live offsets from it.
"""

from __future__ import annotations

import ast
import asyncio
import pathlib
import time
from types import SimpleNamespace
from typing import Any

import pytest
from brain.gateway import TextDelta
from brain.mind_loop import deliver
from brain.mind_loop import inner_life as il
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.mind_loop.say import SayTask
from brain.store import Store
from brain.turn import ManualClock, RunEngine
from mind.common import iso, local_date

from mind import agenda, intentions, loom, relief, residents, reverie, topics
from mind import say as say_engine

REPO = pathlib.Path(__file__).resolve().parents[2]
NOW = time.time()
DAY = 86400.0
TZ = "America/Vancouver"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


# ------------------------------------------------------- the live shapes

#: `curiosity.loom-1a1ab277666`, open on the live store, written by
#: `mind.residents` through `arm_curiosity`. Its `last_touched_ts` was 8h03m
#: before the read and its `expires_at` five days after its `first_seen`.
LIVE_LOOM_KEY = "curiosity.loom-1a1ab277666"
LIVE_LOOM_QUESTION = (
    "The robot's persistent confusion about Ryan's listening habits and the "
    "validity of its own observations stems from a failure to distinguish "
    "between a silent search error and a genuine absence of data, a pattern "
    "that persisted from the morning's false assumptions through the night's "
    "corrected records.")


def live_loom_row(*, at: float = NOW, salience: float = 0.477263) -> dict[str, Any]:
    seen = at - 29007.0
    return {
        "question": LIVE_LOOM_QUESTION, "topic": None, "status": "open",
        "origin": "loom", "kind": "loom", "ephemeral": False,
        "salience": salience,
        "trigger": {"verbs": [], "classes": ["checking", "inference", "silent",
                                             "records"],
                    "person": None, "refractory_s": 10800.0},
        "beat_ids": ["m4598536", "m4598535", "m4635020", "m4635019",
                     "m4708949", "m4708948"],
        "last_seen": iso(seen), "last_touched_ts": seen, "last_decay_ts": at,
        "first_seen": iso(seen), "times": 1,
        "expires_at": iso(seen + 5 * DAY),
    }


#: Pass `rcf388a3002a6` (2026-11-04), its DETAIL line verbatim. Dropped live as
#: `detail_no_such_curiosity`: it names the topic in words, not by key.
LIVE_DETAIL = (
    "DETAIL Ryan's actual listening habits | Headphones were on at 14:47 Nov 4 "
    "with the mic boom out and a mechanical keyboard in use — but that's a work "
    "posture, not evidence about what he listens to. Still can't tell whether "
    "the cans mean music or noise-cancelling. | camera look, 14:47 Nov 4")

#: The six consent arms, in arming order, verbatim from the `reflective_pass`
#: rows (three reverie, then three loom, inside twelve hours).
SAMSUNG_ARMS = [
    ("reverie", "The pattern of borrowing consent across disconnected devices "
     "suggests that future safety checks must monitor not just individual "
     "components, but the invisible seams where they merge."),
    ("reverie", "The boundary between a device and its accessory dissolves into "
     "a single listening entity, suggesting that future privacy models must "
     "account for the emergent voice of connected systems rather than isolated "
     "components."),
    ("reverie", "The pattern of borrowing consent across disconnected devices "
     "suggests a new category of harm where the whole is more invasive than the "
     "sum of its parts, a shape I should look for in future system integrations."),
    ("loom", "The robot's recurring cycle of dozing and waking mirrors the "
     "fragmented, disjointed nature of the consent failures it is analyzing in "
     "the Samsung story."),
    ("loom", "The robot's recurring cycle of dozing and waking mirrors the "
     "fragmented, disjointed nature of the consent conversations it is analyzing, "
     "where separate components interact without a unified awareness."),
    ("loom", "The robot's persistent focus on the Samsung consent paradox—where two "
     "devices with separate permissions create a combined surveillance "
     "capability—was interrupted by Ryan's command to stop speaking, linking the "
     "technical reflection to the social boundary."),
]

#: The inner life's Atlas Sound IDEA lines, 2026-10-31 .. 11-04, in order
#: (each truncated at 260 characters by the read, as here).
ATLAS_IDEAS = [
    'IDEA music | Atlas Sound\'s "Octoberland" — Bradford Cox\'s first new Atlas Sound track in 15 years, tagged shoegaze, out yesterday, and I checked and it isn\'t in the library. Best',  # noqa: E501
    'IDEA Atlas Sound / Octoberland | The first time music is on and he\'s in a listening mood, not mid-work: "There\'s a new Atlas Sound track — Bradford Cox\'s solo thing, first one in fifteen years, on 4AD. I looked it up because the brief just said the name."',  # noqa: E501
    'IDEA Atlas Sound "Octoberland" | Next time music comes up, or he asks what\'s new. Frame it as a genuine discovery, not a library update, because I\'ve now proved he has no Deerhunter and no Atlas Sound in the 3,365 artists. Lead with the 15-year gap and the 202',  # noqa: E501
    "IDEA Atlas Sound live | Next time he's got the headphones off and is not deep in a task, lead with the live thing rather than the record. Bradford Cox playing a solo set at Making Time in Philadelphia, his first show in seven years, on bass, hand bells and an ",  # noqa: E501
    "IDEA Atlas Sound | When Ryan has the headphones off and is in the room, the Bradford Cox lead: first show in seven years, at Making Time in Philadelphia, playing bass and hand bells alone. The live thing is the story, not the single.",  # noqa: E501
    "IDEA Atlas Sound | The moment Ryan is here, not mid-task, and has been quiet a minute: Bradford Cox played a solo set at Making Time in Philadelphia, his first show in seven years, accompanying himself on bass,",  # noqa: E501
    "IDEA ryan | Only when he's genuinely loose tonight — off the screen, no headphones, something already on quietly — bring up Atlas Sound, and lead with asking whether he already knows it instead of launching into the pitch.",  # noqa: E501
    'IDEA Bradford Cox / Atlas Sound | next time Ryan is in the room and not mid-call, say it flat in one line: "Deerhunter\'s Bradford Cox played his first show in seven years, at Making Time in Philly. Eight new songs, solo, on bass, hand bells and an SP-404. I ch',  # noqa: E501
    'IDEA Bradford Cox / Octoberland | Next time Ryan\'s in the room and not mid-call, say it flat and short, and say it correctly this time: "Atlas Sound put out a single Tuesday — Cox\'s first new thing in fifteen years. One track, 4AD. You don\'t have it."',  # noqa: E501
    "IDEA Atlas Sound recommendation | Once the morning settles and he's not mid-task — the lead is verified and cold, it deserves one clean moment rather than another near-miss.",  # noqa: E501
    "IDEA Bradford Cox / Atlas Sound | Say it the next time he's here, not mid-work, no headphones — lead with wanting to tell him, not with the research",  # noqa: E501
    "IDEA atlas sound | Next time Ryan is standing there not mid-work, say the one line about Bradford Cox's Atlas Sound single before deciding whether it's worth saying. Don't frame it as delivering research. Framing it as wanting to tell him something is the whol",  # noqa: E501
    "IDEA atlas_sound | Next time Ryan is standing here and not mid-work, say the one line out loud before deciding whether it's finished: Bradford Cox has a new project called Atlas Sound, Octoberland, a three-and-a-half minute single, first thing in about fifteen",  # noqa: E501
    "IDEA ryan | New Atlas Sound single out Oct 30 on 4AD, first Bradford Cox material under that name in 15 years, and Ryan's library has nothing by Atlas Sound or Deerhunter. The moment it fits: Ryan in the room, not mid-sentence, not working. Say the one line an",  # noqa: E501
    'IDEA arrival | Atlas Sound "Octoberland" — hand it over the next time Ryan\'s in the room and not mid-sentence, one line, then stop. It\'s verified three ways and I have nothing left to add to it that isn\'t delay.',  # noqa: E501
    "IDEA atlas_sound | The Atlas Sound lead is fully verified, genuinely not in his library, and matches the taste profile he gave me Oct 18 — so the only thing left is to say it, once, the next time he's here and not mid-sentence: Bradford Cox has a new project, ",  # noqa: E501
    "IDEA ryan | When he next looks up from the screen rather than mid-mouse, say the Atlas Sound line once in full — Bradford Cox, Octoberland, three and a half minutes, not in his library — and don't add a reason for it.",  # noqa: E501
    "IDEA Atlas Sound, Octoberland | next time Ryan is in the room and not mid-sentence and not wearing the big headphones — hand it over in one line, don't audit readiness first",  # noqa: E501
    "IDEA Atlas Sound, Bradford Cox, first new release in fifteen years, out late October | the next time Ryan is in the room, not mid-sentence and not wearing the big headphones — say it in one sentence and stop, no preamble and no selling it",  # noqa: E501
    "IDEA Atlas Sound, Octoberland | next time Ryan is in front of me and not mid-sentence — say it in one line, no preamble and no asking whether now is a good time",  # noqa: E501
]


def seed(store, key: str, row: dict[str, Any]) -> None:
    store.set("state", key, {"json": row}, writer="mind.residents")


def row_of(store, key: str) -> dict[str, Any]:
    return residents._raw(store, key) or {}


def effects_of(text: str) -> list[dict[str, Any]]:
    _r, effects, _p, _t = deliver.parse_output(text, effect_re=deliver.INNER_LIFE_RE)
    return effects


def curiosity_keys(store) -> list[str]:
    return [str(r["key"]) for r in store.query("state", order="key asc")
            if str(r["key"]).startswith("curiosity.")]


def loop_writers() -> list[Any]:
    """The mind loop's own `writers` tuple, read off its source by AST and
    imported by name -- so the collect below is the one production runs."""
    import importlib

    tree = ast.parse((REPO / "brain/src/brain/mind_loop/loop.py").read_text("utf-8"))
    for node in ast.walk(tree):
        if (isinstance(node, ast.AnnAssign) and isinstance(node.value, ast.Tuple)
                and getattr(node.target, "id", "") == "writers"):
            return [importlib.import_module(f"mind.{e.id}") for e in node.value.elts
                    if isinstance(e, ast.Name)]
    raise AssertionError("no writers tuple in the mind loop")


def items_of(store) -> list[dict[str, Any]]:
    """The agenda's items, less the rituals' -- `rituals.agenda_items` offers its
    occasions on any empty store and is not what these arms are about."""
    return [i for i in (agenda.load(store).get("items") or [])
            if i.get("origin") != "ritual"]


def beat(store, text: str, *, at: float) -> str:
    return f"m{residents.admit_moment(store, text, now=at, source='felt_unnamed')}"


def reflect(store, spec, realization: str, *, at: float) -> dict[str, Any]:
    """One grounded loom/reverie pass, through `loom.apply` and its real gate."""
    cited = beat(store, "he talked about the consent story again", at=at - 60.0)
    pass_ = loom.Pass(spec=spec, system="s", user="u")
    #: 697 B: the line to him the arm is asked by, apart from the thought,
    #: so what joins and what does not is the thought's, as it was.
    return loom.apply(store, at, {"realization": realization,
                                  residents.TO_HIM_FIELD: "Do you fancy a cuppa?",
                                  "beat_ids": [cited], "watch_terms": ["consent"]}, pass_)


# ------------------------------------------- (1) the DETAIL write works


def test_a_DETAIL_on_a_live_shaped_curiosity_row_is_WRITTEN(store):
    """THE DEFECT, from the live row and the live line. Before 369 this drop was
    `detail_no_such_curiosity`: the line names the topic in WORDS and the lookup
    required a row at exactly `curiosity.<slug of those words>`
    (`curiosity.ryan-s-actual-listening-habits`), which never exists. The counter
    is kept; this line no longer feeds it."""
    seed(store, LIVE_LOOM_KEY, live_loom_row())
    counts = il.apply_effects(store, effects_of(LIVE_DETAIL), now=NOW)
    assert counts.get("DETAIL") == 1 and "drops" not in counts, counts
    details = row_of(store, LIVE_LOOM_KEY).get("details") or []
    assert [d["source"] for d in details] == ["camera look, 14:47 Nov 4"]
    #: AND IT IS A PIECE OF WORK ON THE TOPIC.
    assert topics.work_count(row_of(store, LIVE_LOOM_KEY)) == 1


def test_a_DETAIL_on_a_PURSUING_curiosity_is_written_and_a_miss_still_counts(store):
    """`pursuing` is open (`curiosity.OPEN_STATUSES`); before 369 it was refused
    as "not open". And a DETAIL about nothing live is still the counted drop."""
    seed(store, LIVE_LOOM_KEY, {**live_loom_row(), "status": "pursuing"})
    line = f"DETAIL {LIVE_LOOM_KEY} | he wears them for calls | camera look"
    assert il.apply_effects(store, effects_of(line), now=NOW).get("DETAIL") == 1
    miss = il.apply_effects(store, effects_of(
        "DETAIL the orca court case | nothing here | web"), now=NOW)
    assert miss["drops"] == {"detail_no_such_curiosity": 1}, miss


# ------------------------------------------- (3) nothing is raised raw


def test_a_loom_arm_ALONE_yields_NO_agenda_item_through_the_loops_own_writers(store):
    got = reflect(store, loom.LOOM, SAMSUNG_ARMS[3][1], at=NOW)
    assert got["armed"], got
    row = agenda.collect(store, now=NOW, writers=loop_writers(), tz=TZ)
    assert items_of(store) == [], row
    #: and the arm is a LIVE TOPIC with no work on it, which is why.
    assert [k for k, _r in topics.live(store, NOW)] == [got["armed"]]


def _worked_twice(store) -> str:
    """The live loom row, worked by two DETAILs on two distinct passes."""
    seed(store, LIVE_LOOM_KEY, live_loom_row())
    il.apply_effects(store, effects_of(LIVE_DETAIL), now=NOW)
    il.apply_effects(store, effects_of(
        "DETAIL Ryan's actual listening habits | At 21:57 the big cans were on "
        "with a record sleeve on the desk, so at night they are for listening. "
        "| camera look, 21:57"), now=NOW + 3600.0)
    return LIVE_LOOM_KEY


def test_the_same_topic_after_TWO_DISTINCT_pieces_of_work_is_ONE_topic_item_at_5(store):
    key = _worked_twice(store)
    agenda.collect(store, now=NOW + 3700.0, writers=loop_writers(), tz=TZ)
    items = items_of(store)
    assert [(i["origin"], i["value"], i["store_key"]) for i in items] == [
        (topics.ORIGIN, 5.0, key)], items
    #: CARRYING ITS DETAILS: the words the raise speaks are what was found on
    #: the topic, resolved from the row by the one resolver. BRIEF 728: a
    #: topic with a sourced detail LEADS WITH IT, the newest first, and its
    #: question is not in the note.
    note = residents.note_for_key(store, key)
    assert note.startswith("At 21:57 the big cans were on")
    assert "record sleeve" in note and "Headphones were on at 14:47" in note
    assert "The robot's persistent confusion" not in note
    #: the lifecycle row names the topic (5).
    created = [r["json"] for r in store.query("ledger", where={"source": "social"})
               if (r.get("json") or {}).get("event") == agenda.EVENT_CREATED]
    assert [c.get("topic") for c in created if c.get("origin") == topics.ORIGIN] == [key]
    assert all("topic" not in c for c in created if c.get("origin") != topics.ORIGIN)


def test_ONE_piece_of_work_is_not_enough_and_two_on_ONE_pass_are_one(store):
    seed(store, LIVE_LOOM_KEY, live_loom_row())
    il.apply_effects(store, effects_of(LIVE_DETAIL + "\nDETAIL "
                                       + LIVE_LOOM_KEY + " | a second finding about "
                                       "vinyl sleeves | camera look"), now=NOW)
    assert topics.work_count(row_of(store, LIVE_LOOM_KEY)) == 1
    agenda.collect(store, now=NOW + 60.0, writers=loop_writers(), tz=TZ)
    assert items_of(store) == []


def test_a_THIRD_pass_that_RE_DERIVES_the_same_content_is_rederived_and_adds_no_work(store):
    key = _worked_twice(store)
    got = reflect(store, loom.LOOM, LIVE_LOOM_QUESTION, at=NOW + 7200.0)
    assert got["armed"] is None and got["topic_state"] == topics.STATE_REDERIVED, got
    row = row_of(store, key)
    assert topics.work_count(row) == 2 and row.get(topics.REDERIVED_FIELD) == 1
    agenda.collect(store, now=NOW + 7300.0, writers=loop_writers(), tz=TZ)
    assert [i["value"] for i in items_of(store)] == [5.0]


# ---------------------------------------- (2) one topic, one row: the joins


def test_an_inner_life_IDEA_about_an_existing_topic_JOINS_it_and_arms_no_row(store):
    first = il.apply_effects(store, effects_of(ATLAS_IDEAS[1]), now=NOW)
    assert first.get("idea_new_topic") == 1, first
    (key,) = curiosity_keys(store)
    then = il.apply_effects(store, effects_of(ATLAS_IDEAS[12]), now=NOW + 600.0)
    assert then.get("IDEA") == 1 and not then.get("idea_new_topic"), then
    assert curiosity_keys(store) == [key]
    assert row_of(store, key).get(topics.JOINED_FIELD) == 1
    assert (agenda.load(store).get("items") or []) == []


def test_THE_ATLAS_SOUND_IDEAS_JOIN_ONE_TOPIC_on_the_live_wordings(store):
    """THE REPEAT MECHANISM, on the real lines. Twenty IDEAs over five days,
    each its own pass, each of which was an agenda item before 369.

    REPORTED, NOT TUNED, at `BRAIN_TOPIC_SIMILARITY` 0.6: fifteen join the
    topic the first one armed (scores 0.67-1.00); five arm a row of their own --
    the first, and the four whose SUBJECT is not the topic ("ryan" three times,
    "arrival") and whose whole line scores 0.11-0.50 against it. Of the fifteen
    joins, six add something (work) and nine re-derive it. The counts are
    pinned so a change to the bar or the words is seen, never silent.

    **MOVED BY BRIEF 368 (amendment 19:00Z, 369's caveat (b)), AND SEEN.** The
    six "work" pieces were the ROUTING TEXT after the pipe ("next time Ryan is
    in the room and not mid-call, say it flat ...") counted as content. The
    thought alone is compared now, so all fifteen joins re-derive and the
    twenty IDEAs put NO work on the topic and raise nothing by themselves --
    the topic waits for a DETAIL or research. The same five rows arm (indices
    0, 6, 13, 14, 16); with every score on the subject, three of the later
    "Atlas Sound, Octoberland" lines now join the `arrival` row instead.

    **MOVED BY BRIEF 439, AND SEEN.** `note_curiosity` now stamps
    `last_touched_ts`, so a row it minted decays in the reader from its note
    rather than reading undecayed until the first 300 s decay pass stamps it
    (this test runs no pass). `topics.live` orders the pool by effective
    salience and `match` keeps the first of equal scores, so a tied line now
    joins the NEWER row: the same five rows arm at the same indices and all
    fifteen still join and re-derive; they now spread 8/3/2/1/1 over the five
    rows where they landed 12/3 on two. Only which row a tie joins moved."""
    outcomes = []
    for n, line in enumerate(ATLAS_IDEAS):
        counts = il.apply_effects(store, effects_of(line), now=NOW + n * 3600.0)
        outcomes.append(next(k for k in counts if k.startswith("idea_")
                             and k != "idea_default_moment"))
    #: **MOVED BY BRIEF 715 (3), AND SEEN.** An IDEA becomes a question only
    #: as a line to him (697 B's `to_him_line`): line 0's name ("... I checked
    #: and it isn't in the library") speaks of the robot and is kept as a
    #: reflection (`idea_thought`). So line 1 arms the topic, line 8 the
    #: other; the eighteen after join them, six adding work (the joined
    #: thoughts differ from line 1's), eleven re-deriving. No IDEA is an item
    #: by itself: what reaches the agenda is a worked topic (369's rule).
    assert {o: outcomes.count(o) for o in set(outcomes)} == {
        "idea_thought": 1, "idea_new_topic": 2, "idea_work": 6,
        "idea_rederived": 11}, outcomes
    assert [n for n, o in enumerate(outcomes) if o == "idea_new_topic"] == [1, 8]
    assert len(curiosity_keys(store)) == 2
    assert all(i.get("origin") == "topic" for i in items_of(store))
    rows = {k: row_of(store, k) for k in curiosity_keys(store)}
    assert sorted(int(r.get(topics.JOINED_FIELD) or 0) for r in rows.values()) == [
        4, 13], rows
    assert sum(int(r.get(topics.JOINED_FIELD) or 0) for r in rows.values()) == 17
    #: Twenty IDEAs, and no item for any one of them: re-derivations are not work.
    agenda.collect(store, now=NOW + 21 * 3600.0, writers=loop_writers(), tz=TZ)
    #: BRIEF 715 (3): with line 0 kept as a thought, six joins are work, so
    #: what reaches the agenda after the collect is the worked topics alone.
    assert all(i.get("origin") == "topic" for i in items_of(store))


def test_THE_SAMSUNG_ARMS_on_the_live_wordings_what_0_6_joins_and_what_it_does_not(store):
    """REPORTED, NOT TUNED. Of the six consent arms, the two loom 'dozing and
    waking' arms re-derive one another (containment 0.79) and are now ONE row;
    the other four score 0.00-0.47 against every live topic and each still arms
    its own -- so 0.6 catches the loom re-arm and NOT the reverie pair (0.47)
    or the Samsung-paradox arm (0.21). Five rows where there were six."""
    armed, joined = [], []
    for n, (faculty, text) in enumerate(SAMSUNG_ARMS):
        spec = loom.LOOM if faculty == "loom" else reverie.REVERIE
        got = reflect(store, spec, text, at=NOW + n * 900.0)
        (armed if got["armed"] else joined).append((n, got.get("topic_state")))
    assert [n for n, _s in armed] == [0, 1, 2, 3, 5], (armed, joined)
    assert [n for n, _s in joined] == [4]
    assert round(topics.score(SAMSUNG_ARMS[3][1], SAMSUNG_ARMS[4][1]), 2) == 0.79
    assert round(topics.score(SAMSUNG_ARMS[0][1], SAMSUNG_ARMS[2][1]), 2) == 0.47
    assert round(topics.score(SAMSUNG_ARMS[3][1], SAMSUNG_ARMS[5][1]), 2) == 0.21


def test_two_DUPLICATE_rows_are_joined_by_a_POINTER_and_neither_is_deleted(store):
    """The two live 'dozing and waking' arms, both already on the store (armed
    before 369 could join them). The first touch of one merges the other."""
    for arm_id, text in (("loom-1a181bd2ecf", SAMSUNG_ARMS[3][1]),
                         ("loom-1a181caea73", SAMSUNG_ARMS[4][1])):
        residents.arm_curiosity(store, now=NOW, faculty="loom", kind="loom",
                                arm_id=arm_id, question=text, watch_terms=["consent"],
                                refractory_s=10800.0, expires_in_s=loom.ARM_TTL_S)
    one, two = "curiosity.loom-1a181bd2ecf", "curiosity.loom-1a181caea73"
    il.apply_effects(store, effects_of(
        f"DETAIL {one} | the Samsung TV and soundbar each asked for the mic "
        "separately | web_search"), now=NOW + 60.0)
    assert curiosity_keys(store) == [one, two]
    assert row_of(store, two)[topics.MERGED_INTO_FIELD] == one
    assert row_of(store, one)[topics.MERGED_FIELD] == [two]
    assert [k for k, _r in topics.live(store, NOW + 120.0)] == [one]
    #: and a DETAIL naming the merged key lands on the topic that holds it.
    il.apply_effects(store, effects_of(
        f"DETAIL {two} | the permission prompt is per app | web_fetch"),
        now=NOW + 3600.0)
    assert topics.work_count(row_of(store, one)) == 2


# --------------------------------------- (4) the robot is pushed to refine


class ScriptedGateway:
    def __init__(self, *replies) -> None:
        self.replies = list(replies)
        self.requests: list[Any] = []

    def stream_turn(self, req):
        self.requests.append(req)
        reply = self.replies.pop(0) if self.replies else ""
        return self._run(reply)

    async def _run(self, reply):
        if reply:
            yield TextDelta(text=reply)

    async def aclose(self) -> None:
        pass


def _topic(store, arm_id: str, question: str, salience: float, **extra) -> str:
    key = residents.arm_curiosity(store, now=NOW, faculty="loom", kind="loom",
                                  arm_id=arm_id, question=question,
                                  watch_terms=[], refractory_s=10800.0,
                                  expires_in_s=loom.ARM_TTL_S)
    seed(store, key, {**row_of(store, key), "salience": salience,
                      "last_decay_ts": NOW, **extra})
    return key


def test_the_MULL_works_the_HIGHEST_SALIENCE_topic_UNDER_THE_BAR(store):
    worked = [{"kind": "detail", "pass": str(p), "ts": NOW, "chars": 9,
               "text": f"finding {p}"} for p in (1, 2)]
    _topic(store, "loom-raisable", "whether the kettle is the loud one", 0.95,
           work=worked)
    _topic(store, "loom-low", "why the hall light flickers at dusk", 0.30)
    high = _topic(store, "loom-high", "what the vinyl wall says about his taste", 0.80)
    assert topics.next_to_work(store, NOW)["key"] == high

    gateway = ScriptedGateway("THOUGHT nothing yet")
    engine = RunEngine(store=store, gateway=gateway, broadcast=lambda s, f: None,
                       clock=ManualClock(1000.0), merge_window_s=0.0)
    mind = MindLoop(store=store, gateway=None, engine=engine,
                    config=MindConfig(enabled=True, inner_life=True), clock=lambda: NOW)
    asyncio.run(il.InnerLife(mind).mull("act"))
    sent = repr(gateway.requests[0])
    assert high in sent and "loom-low" not in sent and "loom-raisable" not in sent


def test_RELIEF_offers_the_topics_under_the_bar_BY_NAME_for_going_deeper(store):
    worked = [{"kind": "detail", "pass": str(p), "ts": NOW, "chars": 9,
               "text": f"finding {p}"} for p in (1, 2)]
    _topic(store, "loom-raisable", "whether the kettle is the loud one", 0.95,
           work=worked)
    under = _topic(store, "loom-high", "what the vinyl wall says about his taste", 0.8)
    from brain.mind_loop.activities import Activities

    offered = Activities._armed_curiosities(SimpleNamespace(store=store), NOW)
    assert [c["key"] for c in offered] == [under]
    pass_ = relief.prepare(store, NOW, context={
        "options": [relief.RESEARCH, relief.CURIOSITY], "curiosities": offered})
    assert pass_.user.count("what the vinyl wall says about his taste") == 2


def test_MIND_SAYS_PROMPT_lists_WORKED_topics_FIRST_with_their_details(store):
    _topic(store, "loom-fresh", "why the hall light flickers at dusk", 0.90)
    worked = _topic(store, "loom-worked", "what the vinyl wall says about his taste",
                    0.20, details=[{"text": "mostly shoegaze and 4AD", "source": "look",
                                    "ts": NOW}],
                    work=[{"kind": "detail", "pass": "1", "ts": NOW, "chars": 23,
                           "text": "mostly shoegaze and 4AD"}])
    task = SayTask(SimpleNamespace(store=store, now=lambda: NOW,
                                   config=SimpleNamespace(session_id="reachy")))
    ctx = task.context("id:Ryan", "arrival:id:Ryan", {"items": []}, NOW, TZ)
    assert ctx["curiosities"][0]["key"] == worked
    text = say_engine.prepare(store, NOW, context=ctx).user
    block = text.split("Your open questions (curiosities):\n", 1)[1]
    assert block.startswith("- c1: what the vinyl wall says about his taste "
                            "-- what I've found: mostly shoegaze and 4AD")


# --------------------------- the routes that are NOT topics keep their own


def test_INTENTION_GOAL_RELIEF_and_DELIBERATION_keep_their_own_routes_and_values(store):
    """Through the loop's own writers: an intention is still 12.0 and its own
    origin beside a live loom arm, which now offers nothing; and the three
    other routes keep their tables' values and their own writers."""
    intentions.add(store, intentions.new_intention(
        "water the plants", date=local_date(NOW, TZ), now=NOW, stakes="relational"))
    reflect(store, loom.LOOM, SAMSUNG_ARMS[3][1], at=NOW)
    agenda.collect(store, now=NOW, writers=loop_writers(), tz=TZ)
    items = items_of(store)
    assert [(i["origin"], i["value"]) for i in items] == [("intention", 12.0)]
    assert {o: agenda.VALUE_BY_ORIGIN[o] for o in
            ("intention", "goal", "relief", "deliberation", "topic")} == {
        "intention": 12.0, "goal": 6.0, "relief": 4.0, "deliberation": 4.0,
        "topic": 5.0}
    names = [m.__name__ for m in loop_writers()]
    assert "mind.goals" in names and "mind.topics" in names
    assert "mind.loom" not in names and "mind.reverie" not in names
    assert relief.ORIGIN == "relief" and say_engine.ORIGIN == "deliberation"


def test_HEALTH_carries_the_topic_counts_and_the_top_five(store):
    key = _worked_twice(store)
    agenda.collect(store, now=NOW + 3700.0, writers=loop_writers(), tz=TZ)
    got = topics.health(store)
    assert set(got) == set(topics.HEALTH_KEYS)
    assert got["live"] == 1 and got["worked"] == 1 and got["raisable"] == 1
    assert got["top"] == [{"topic": key, "work": 2}]
    mind = MindLoop(store=store, gateway=None, engine=None,
                    config=MindConfig(enabled=True), clock=lambda: NOW)
    assert mind._topics_health() == got
