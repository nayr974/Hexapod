"""BRIEF 720: a passing gesture is not a thing to remark on.

Live 2026-12-01 01:58Z, session `reachy`: "Hey Robot." -- "Hey. Back from
eating and brushing your teeth, I see. What's up?" -- "Why do you think I was
brushing my teeth?" -- "Saw you wipe your mouth with your arm a minute ago" --
"Yeah, I don't brush my teeth with my hand." Part 1 (the report of 720):
the greeting's run (`ra60a9f8dc0fc`, turn_request ledger 8022154) was SHOWN
both: a Just-noticed line made 19 min 48 s earlier and five faint,
unconfirmed scene events, one a red cup misread as a toothbrush (sev 8022048,
the highest novelty of the five for being new).

The instance's rows below are the live ones, verbatim (ids, stamps, texts,
scores); every instant here is derived from them, or from a row this file
seeds. Each test was seen RED on the pre-720 tree (origin/main a1f1e9665).
"""

from __future__ import annotations

import pathlib
import re
import time

import pytest
from brain.context import blocks, sighting
from brain.social import sight_close
from brain.store import Store
from brain.turn import rows as turn_rows
from mind.common import epoch, iso

from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
LIVE = "reachy"

#: The greeting's admission and his turn (turns 47791, 47792, 47793).
TURN_TS = "2026-12-01T01:58:15.141Z"
LAST_REPLY_TS = "2026-12-01T01:10:23.344Z"
GREETING = "Hey. [EMOTION:happy] Back from eating and brushing your teeth, I see. What's up?"
HIS_CORRECTION = "Why do you think I was brushing my teeth?"
GREETING_RUN = "ra60a9f8dc0fc"

#: The scene events of the three minutes before the greeting, verbatim:
#: (ledger id, ts, text, salience, novelty, vl_score, emitted). None confirmed.
INSTANCE_EVENTS = (
    (8022125, "2026-12-01T01:58:08.033Z", "moves arm", 0.3307, 0.8041, 0.2, True),
    (8022105, "2026-12-01T01:57:48.656Z", "lowers hand from neck", 0.2296, 0.4034, 0.2, False),
    (8022088, "2026-12-01T01:57:33.972Z", "lowers hand from face", 0.2233, 0.3672, 0.2, False),
    (8022066, "2026-12-01T01:57:14.182Z", "wipes mouth with arm", 0.43, 0.4759, 0.5, True),
    (8022048, "2026-12-01T01:57:02.049Z", "moves toothbrush away from mouth", 0.5061, 0.7931,
     0.5, True),
    (8022039, "2026-12-01T01:56:41.828Z", "touches his face", 0.2359, 0.3968, 0.2, False),
    (8022029, "2026-12-01T01:56:35.740Z", "turns head to the left", 0.3997, 0.1088, 0.6, True),
    (8021936, "2026-12-01T01:55:29.389Z", "pauses eating and looks up", 0.5425, 0.6639, 0.6,
     True),
)
#: The subconscious surface's entry that rode (ledger 8019948), verbatim.
INSTANCE_NOTICED = {"text": "he stops eating and looks up from the bowl",
                    "at": 1796089107.4942594, "strength": 5, "kind": "notice",
                    "ledger_id": 8019948, "source": "camera"}
#: The 01:57:27 gist the greeting's Scene line carried (sha-verified, part 1).
INSTANCE_GIST = "One shirtless man is sitting in a room that is illuminated by strong green light."


def _rows(events=INSTANCE_EVENTS, *, confirmed: bool = False):
    return [{"id": lid, "json": {"event": "sev_event", "ts": ts, "text": text,
                                 "salience": sal, "novelty": nov, "vl_score": vl,
                                 "emitted": emitted, "confirmed": confirmed,
                                 "doing": "sitting at a table"}}
            for lid, ts, text, sal, nov, vl, emitted in events]


def _room(now: float, *, doing: str = "sitting at a table", confirmed: bool = False,
          gist: str = INSTANCE_GIST) -> dict:
    return {"ts": iso(now - 0.9), "camera_ok": True, "people": 1, "unknowns": 0,
            "names": ["Ryan"],
            "gist": {"text": gist, "ts": iso(now - 48.0)},
            "doing": {"text": doing, "ts": iso(now - 7.0), "confirmed": confirmed}}


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-720.db") as handle:
        yield handle


# ------------------------------------------------- (1) the Just-noticed line


def test_the_instances_twenty_minute_old_notice_is_not_fresh():
    """(1) RED on a1f1e9665: the fresh rule had no age bound, and the 01:38
    notice rode the 01:58 greeting because the last reply was 01:10. MUTATION:
    drop the age term from the fresh branch -> it rides again."""
    now, last = epoch(TURN_TS), epoch(LAST_REPLY_TS)
    surface = {**INSTANCE_NOTICED, "recent": [INSTANCE_NOTICED]}
    assert blocks.pick_noticed(surface, now=now, last_turn_at=last) is None
    #: the same thought a minute old is still fresh -- the bound, not a ban
    young = {**INSTANCE_NOTICED, "text": "a silver thermos new on the desk",
             "at": now - 60.0}
    got = blocks.pick_noticed({**young, "recent": [young]}, now=now, last_turn_at=last)
    assert got is not None and got["rule"] == "fresh"


def test_the_fresh_bound_is_the_standing_rules_own():
    """The bound is one number: 457's standing bound, now on both branches."""
    now = epoch(TURN_TS)
    entry = {**INSTANCE_NOTICED, "text": "a silver thermos new on the desk"}
    at_edge = {**entry, "at": now - blocks.NOTICED_MAX_AGE_S + 1.0}
    past = {**entry, "at": now - blocks.NOTICED_MAX_AGE_S - 1.0}
    assert blocks.pick_noticed({**at_edge, "recent": [at_edge]}, now=now,
                               last_turn_at=now - 3600.0) is not None
    assert blocks.pick_noticed({**past, "recent": [past]}, now=now,
                               last_turn_at=now - 3600.0) is None


def test_a_passing_moment_from_the_camera_does_not_ride_but_his_words_do():
    """(a) RED: a camera notice of a gesture rode. MUTATION: drop
    `_noticed_rides` -> the gesture rides; drop its source exemption -> his
    words about a gesture are withheld."""
    now = epoch(TURN_TS)
    seen = {**INSTANCE_NOTICED, "text": "he stops eating and looks up", "at": now - 30.0}
    assert blocks.pick_noticed({**seen, "recent": [seen]}, now=now,
                               last_turn_at=now - 300.0) is None
    said = {**seen, "text": "he says he stopped eating to look up", "source": "his words"}
    got = blocks.pick_noticed({**said, "recent": [said]}, now=now, last_turn_at=now - 300.0)
    assert got is not None and got["text"] == said["text"]
    thing = {**seen, "text": "a silver thermos new on the desk"}
    assert blocks.pick_noticed({**thing, "recent": [thing]}, now=now,
                               last_turn_at=now - 300.0) is not None


# ---------------------------------------------- (2), (a), (b) the room block


def test_the_instances_room_block_carries_none_of_its_gestures():
    """(2) RED: the five faint, unconfirmed events and the sustained state all
    rode, the misread toothbrush among them. MUTATION: rank or admit by
    salience -> the toothbrush rides."""
    now = epoch(TURN_TS)
    text = blocks.render_room(_room(now), (), now=now, events=_rows())
    for _lid, _ts, words, *_ in INSTANCE_EVENTS:
        assert words not in text, text
    assert "sitting at a table" not in text
    #: the Scene line is no gesture and still rides, under the caution
    assert f"Scene (vlm, 48 s ago): {INSTANCE_GIST}" in text
    assert sighting.SIGHT_HEADER in text
    assert text.index(sighting.SIGHT_HEADER) < text.index("Scene (vlm")


def test_the_inner_lifes_own_block_keeps_its_passing_moments(store):
    """(a): a passing moment stays the inner life's -- its pass's room block
    is 380's, every line. MUTATION: render the inner life's block for a reply
    -> its gestures are gone."""
    from brain.context.assembly import ROOM_SLOT, ContextAssembler, LiveBlockSource

    from tests.rules.test_404_what_is_on_its_mind_reaches_the_prompt import PROMPTS

    now = time.time()
    store.set("state", "room_now", {"json": _room(now, confirmed=True)},
              writer="perception.room")
    store.append("ledger", {"source": "perception", "json": {
        "event": "sev_event", "ts": iso(now - 20.0), "text": "wipes mouth with arm",
        "emitted": True, "confirmed": False, "salience": 0.43, "novelty": 0.47,
        "vl_score": 0.5}}, writer="perception.sev")
    asm = ContextAssembler(PROMPTS, count_tokens=lambda t: len(t.split()),
                           live=LiveBlockSource(store))
    inner = asm.build("[inner life] something happened", inner_life=True)
    reply = asm.build("Hey Robot.")
    (inner_room,) = [b.text for b in inner.slots if b.name == ROOM_SLOT]
    (reply_room,) = [b.text for b in reply.slots if b.name == ROOM_SLOT]
    assert "wipes mouth with arm" in inner_room and "Doing (sev, " in inner_room
    assert "wipes mouth with arm" not in reply_room
    assert "sitting at a table" not in reply_room


def test_novelty_alone_never_promotes_a_line():
    """(2): the misread scored the highest novelty; novelty and salience are
    never read. MUTATION: `stood_behind` on salience -> the novel line rides."""
    now = epoch(TURN_TS)
    novel = (1, "2026-12-01T01:57:02.049Z", "opens a red cup", 0.95, 1.0, 0.5, True)
    told = (2, "2026-12-01T01:57:30.000Z", "takes off headphones", 0.55, 0.1, 0.8, True)
    rows = _rows((novel, told))
    got = blocks.riding_events(rows, now=now)
    assert [e["text"] for e in got] == ["takes off headphones"]
    #: and a ranked pair is ordered by the model's own score, not novelty
    both = _rows(((3, "2026-12-01T01:57:40.000Z", "puts on headphones", 0.99, 1.0, 0.8, True),
                  (4, "2026-12-01T01:57:10.000Z", "throws a white controller", 0.4, 0.0,
                   0.9, True)))
    assert [e["text"] for e in blocks.riding_events(both, now=now)] == [
        "throws a white controller", "puts on headphones"]


def test_a_passing_moment_is_cut_before_the_top_five():
    """(2): five confirmed gestures cannot push out a lasting line.
    MUTATION: cut to five before the kind filter -> the lasting line is lost."""
    now = epoch(TURN_TS)
    stamp = "2026-12-01T01:57:5{}.000Z"
    gestures = [(10 + n, stamp.format(n), "touches his face", 0.6, 0.2, 0.9, True)
                for n in range(6)]
    lasting = (99, "2026-12-01T01:56:00.000Z", "takes off headphones", 0.4, 0.2, 0.8, True)
    got = blocks.riding_events(_rows((*gestures, lasting)), now=now)
    assert [e["text"] for e in got] == ["takes off headphones"]


def test_a_lasting_sighting_rides_worded_as_seen():
    """(a), (b): a lasting kind still rides, as a sighting under the camera's
    caution; a confirmed steady state rides as seen, never as "Doing"."""
    now = epoch(TURN_TS)
    rows = _rows(((7, "2026-12-01T01:57:00.000Z", "takes off headphones", 0.5, 0.2, 0.8,
                   True),))
    shown: list[int] = []
    text = blocks.render_room(_room(now, doing="playing a video game with a controller",
                                    confirmed=True), (), now=now, events=rows, shown=shown)
    assert "- seen 75 s ago: takes off headphones" in text, text
    assert "- seen steadily (7 s ago): playing a video game with a controller" in text
    assert "Doing (" not in text and "Happening (" not in text
    assert shown == [7]
    #: an unconfirmed steady state does not ride
    bare = blocks.render_room(_room(now, doing="playing a video game with a controller"),
                              (), now=now, events=rows)
    assert "playing a video game" not in bare


@pytest.mark.parametrize("caption", [
    "wipes mouth with arm", "turns head to the left", "pauses eating and looks up",
    "lifts spoon to mouth", "moves hand from mouse to keyboard", "leans back in chair",
    "stands up", "yawns widely", "touches his face", "scratches head",
    "lifts the mug to his mouth"])
def test_a_caption_about_his_body_or_posture_is_a_passing_moment(caption):
    assert sighting.kind_of_sighting(caption) == sighting.PASSING


@pytest.mark.parametrize("caption", [
    "moves toothbrush away from mouth", "takes off headphones",
    "opens the yellow bag of chips", "throws a white controller",
    "The room lights turn off.", "picks up a blue object"])
def test_a_caption_naming_a_thing_is_a_lasting_kind(caption):
    assert sighting.kind_of_sighting(caption) != sighting.PASSING


# ------------------------------------------------- 711's rule, held equal


def test_the_kind_rule_is_711s_mirrored():
    """`brain.context` never imports `mind`: the rule is mirrored and held
    equal here, pattern for pattern and over 711's own forty-one questions and
    the instance's captions."""
    import json

    from mind import worth

    for name in ("_OWN", "_MOMENT", "_PERSON", "_EVENT", "_WORK"):
        assert getattr(sighting, name) == getattr(worth, name), name
    for name in ("PASSING", "THING", "PERSON", "EVENT", "WORK", "OWN"):
        assert getattr(sighting, name) == getattr(worth, name), name
    asks = json.loads((REPO / "bench/711/asks.json").read_text())["rows"]
    corpus = [str(r.get("words") or r.get("question") or "") for r in asks]
    corpus += [e[2] for e in INSTANCE_EVENTS] + [GREETING, HIS_CORRECTION]
    assert len(corpus) > 40
    for text in corpus:
        assert sighting.kind_of(text) == worth.kind_of(text), text
        assert sighting.strip_tags(text) == worth.strip_tags(text)


# ---------------------------------------------------- (3), (c) his correction


def test_his_correction_is_read_with_the_robots_previous_line():
    """(3): a rule on his words TOGETHER with the line before. MUTATION: drop
    the previous line's overlap -> any "I don't" closes things."""
    shown = ["moves toothbrush away from mouth", "pauses eating and looks up"]
    assert sighting.corrected(HIS_CORRECTION, GREETING, shown)
    assert sighting.corrected("Yeah, I don't brush my teeth with my hand.",
                              "Saw you wipe your mouth with your arm a minute ago.",
                              ["wipes mouth with arm"])
    assert sighting.corrected("No, that's a cup.", "Is that a toothbrush?",
                              ["moves toothbrush away from mouth"])
    #: his words alone are no correction of a sighting
    assert not sighting.corrected("I don't know, what's up with you?",
                                  "How was the drive back?", shown)
    closed = sighting.closing_stems(GREETING, shown, his=HIS_CORRECTION)
    assert sighting.overlaps("moves toothbrush away from mouth", closed)
    assert "brush" in closed and "teeth" in closed


def _seed_greeting(store, *, now: float, vl: float = 0.8,
                   corrected: bool = True) -> dict[str, int]:
    ids = {}
    for words, age in (("moves toothbrush away from mouth", 70.0),
                       ("takes off headphones", 40.0)):
        ids[words] = int(store.append("ledger", {"source": "perception", "json": {
            "event": "sev_event", "ts": iso(now - age), "text": words, "emitted": True,
            "confirmed": False, "salience": 0.5, "novelty": 0.8, "vl_score": vl}},
            writer="perception.sev"))
    store.append("turns", {"session_id": LIVE, "role": "user", "text": "Hey Robot.",
                           "source": "voice"}, writer="test")
    store.append("turns", {"session_id": LIVE, "role": "assistant", "text": GREETING,
                           "run_id": GREETING_RUN, "speech_outcome": "spoken"}, writer="test")
    store.append("ledger", {"source": "gateway", "json": {
        "event": turn_rows.TURN_REQUEST_EVENT, "run_id": GREETING_RUN, "request_index": 1,
        turn_rows.TURN_REQUEST_NOTICED: {"text": INSTANCE_NOTICED["text"]},
        turn_rows.TURN_REQUEST_SIGHTINGS: {"happening_ids": sorted(ids.values()),
                                           "closed": None}}}, writer="brain.turn")
    if corrected:
        store.append("turns", {"session_id": LIVE, "role": "user", "text": HIS_CORRECTION,
                               "source": "voice"}, writer="test")
    return ids


def test_his_correction_closes_the_cited_event_and_its_neighbours(store):
    """(c) RED: nothing closed; the next frame carried the same lines.
    MUTATION: drop the shown ids' overlap -> the toothbrush stays open."""
    now = time.time()
    ids = _seed_greeting(store, now=now)
    got = sight_close.reads(store, session_id=LIVE, user_text=HIS_CORRECTION)
    assert ids["moves toothbrush away from mouth"] in got["ids"]
    assert ids["takes off headphones"] not in got["ids"]
    rows = store.query("ledger", where={"source": "perception", "event": "sev_event"},
                       order="id desc")
    text = blocks.render_room(_room(now, gist="A man sits at a desk with shelves behind him."),
                              (), now=now, events=rows, closed=got)
    assert "toothbrush" not in text and "takes off headphones" in text, text
    #: a neighbour in meaning, not cited: a new caption sharing a closed word
    later = {"id": 1, "json": {"event": "sev_event", "ts": iso(now - 5.0), "emitted": True,
                               "text": "holds a toothbrush", "vl_score": 0.9}}
    assert blocks.riding_events([later], now=now, closed_stems=got["stems"]) == []
    #: and the Just-noticed line sharing a closed word does not ride
    entry = {**INSTANCE_NOTICED, "text": "a red toothbrush on the desk", "at": now - 20.0}
    assert blocks.pick_noticed({**entry, "recent": [entry]}, now=now, last_turn_at=now - 60,
                               closed_stems=got["stems"]) is None


def test_no_correction_closes_nothing(store):
    now = time.time()
    _seed_greeting(store, now=now, corrected=False)
    assert sight_close.reads(store, session_id=LIVE, user_text="Not much, you?") == \
        sight_close.EMPTY


def test_the_next_frame_drops_them_and_the_row_records_it(store):
    """(c), (3): the reply to his correction is built without the closed
    lines, and the assembled context says what rode and what was closed, for
    the turn_request row. MUTATION: drop `closed=` at the render -> the
    toothbrush rides into the reply to his correction."""
    from brain.context.assembly import ROOM_SLOT, ContextAssembler, LiveBlockSource
    from brain.context.history import HistorySource

    from tests.rules.test_404_what_is_on_its_mind_reaches_the_prompt import PROMPTS

    now = time.time()
    ids = _seed_greeting(store, now=now)
    store.set("state", "room_now", {"json": _room(now, gist="A man at a desk.")},
              writer="perception.room")
    built = ContextAssembler(PROMPTS, count_tokens=lambda t: len(t.split()),
                             live=LiveBlockSource(store), history=HistorySource(store))
    ahead = built.take_ahead(LIVE, user_text=HIS_CORRECTION)
    ctx = built.build(HIS_CORRECTION, session_id=LIVE, ahead=ahead)
    (room,) = [b.text for b in ctx.slots if b.name == ROOM_SLOT]
    assert "toothbrush" not in room and "takes off headphones" in room, room
    assert ctx.sightings["happening_ids"] == [ids["takes off headphones"]]
    assert ids["moves toothbrush away from mouth"] in ctx.sightings["closed"]["ids"]
    row = turn_rows.build_turn_request_row(
        run_id="r", session_id=LIVE, request_index=1, tier="a", messages=[], tools=[],
        max_tokens=1, temperature=None, stop=[], priority=0, thinking=False,
        thinking_budget=None, continue_final_message=False, directive=None,
        directive_is_ours=False, sightings=ctx.sightings)
    assert row[turn_rows.TURN_REQUEST_SIGHTINGS]["happening_ids"] == [
        ids["takes off headphones"]]
    assert "brush" in row[turn_rows.TURN_REQUEST_SIGHTINGS]["closed"]["stems"]
    assert turn_rows.TURN_REQUEST_SIGHTINGS in turn_rows.TURN_REQUEST_WRITES


def test_the_engine_records_what_the_prompt_carried():
    """(3): the run takes the assembled sightings and the request row writes
    them. MUTATION: drop either line -> the row's key is always None."""
    src = (REPO / "brain/src/brain/turn/engine.py").read_text()
    assert re.search(r"run\.sightings = dict\(seen\)", src)
    assert "sightings=run.sightings" in src


# ------------------------------------------------------------- (4) the prompt


def test_the_voice_prompts_background_rule_names_the_seen_lines():
    """(4) RED: AGENTS.md named the freshness line, presence, Scene and the
    roster, and never the Doing or Happening lines (brief 380)."""
    text = (REPO / "prompts/AGENTS.md").read_text()
    (line,) = [ln for ln in text.splitlines() if "Treat as background" in ln]
    assert "Doing" in line and "Happening" in line and "`- seen`" in line
    assert "never a thing to remark on" in line
