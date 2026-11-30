"""BRIEF 697, landing A: the agenda names things it could say (the plain defects).

Ryan's ruling on 664 ("All the suggestions"), its proposals 1, 3 and 5 as
written in `docs/results/664-agenda-audit.md`, from the raw rows in
`bench/664/items.tsv`:

(1) an inner-life IDEA's new topic is named by its SUBJECT alone; the routing
    text after the pipe is kept as the topic item's moment and why
    (`inner_life.idea_parts`, `topics.stamp_idea`, `topics.idea_routing`).
    664: 28 of 31 IDEA names carried ` | <moment>` or "next time ...".
(3) a page-card question is made from the page's DISPLAY NAME, never its id,
    and the writer asks each gap as ONE question to him
    (`page_cards.display_name`, `question_for`, `SYSTEM`).
(5) the decider is shown ONE ENTRY PER RECORD (`agenda.DUE_SAME_RECORD`;
    664: 19 records offered at once as a `topic` and a `curiosity` item), and
    a goal finding is named by WHAT WAS FOUND (`goals.finding_name`; 664: a
    goal's title on up to six findings).

NOTHING ALREADY MINTED IS REWRITTEN: a finding kept before keeps its subject,
a page gap armed before keeps its question, a record noted twice is never
stamped. DOUBLES ONLY: a real `Store` under tmp_path, never the live one.
Every arm was seen red on bae005cd9.
"""

from __future__ import annotations

import csv
import pathlib

import pytest
from brain.mind_loop import inner_life as il
from brain.store import Store

from mind import agenda, curiosity, goals, page_cards, pages, pursuit, topics
from tests.rules.test_492_a_goal_step_is_carried_out import MTG, SOURCE, seeded_wall

REPO = pathlib.Path(__file__).resolve().parents[2]
ITEMS_664 = REPO / "bench" / "664" / "items.tsv"
HIM = "id:Ryan"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-697a.db") as handle:
        yield handle


def _rows(store, prefix: str) -> dict[str, dict]:
    out = {}
    for r in store.query("state", order="key asc"):
        if str(r["key"]).startswith(prefix):
            out[str(r["key"])] = r["json"] if isinstance(r["json"], dict) else {}
    return out


def _664(faculty: str) -> list[dict]:
    with ITEMS_664.open() as fh:
        return [r for r in csv.DictReader(fh, delimiter="\t")
                if r["minting_faculty"] == faculty]


# ------------------------------------------- (1) an IDEA by its subject alone


def _idea(store, line: str, now: float = 1_000_000.0) -> tuple[str, dict]:
    _r, effects, _p, _t = il.deliver.parse_output(line, effect_re=il.deliver.INNER_LIFE_RE)
    counts = il.apply_effects(store, effects, now=now)
    assert counts.get("idea_new_topic") == 1, counts
    ((key, row),) = _rows(store, "curiosity.").items()
    return key, row


def test_an_ideas_new_topic_is_named_by_its_subject_and_keeps_its_routing(store):
    """664's live line, verbatim. MUTATION: mint `line[:500]` again in
    `_idea_topic` and the question carries the pipe and "next time"."""
    #: BRIEF 715 (3): an IDEA becomes a question only as a line to him, so
    #: 664's "on his desk" is said "on your desk" here.
    key, row = _idea(store, "IDEA the red box on your desk this morning | next time he's "
                            "back at the desk and it's in view, ask what it was rather "
                            "than describing it")
    assert row["question"] == "the red box on your desk this morning"
    assert row[topics.IDEA_WHY_FIELD] == ("next time he's back at the desk and it's in "
                                          "view, ask what it was rather than describing it")
    assert topics.IDEA_MOMENT_FIELD not in row
    assert topics.idea_routing(row) == (agenda.MOMENT_ATTENTIVE, row[topics.IDEA_WHY_FIELD])


def test_a_moment_named_after_the_pipe_is_the_items_moment(store):
    key, row = _idea(store, "IDEA how long this desk session is running | quiet_settled "
                            "— ask if he's been at it a while")
    assert row["question"] == "how long this desk session is running"
    assert row[topics.IDEA_MOMENT_FIELD] == agenda.MOMENT_QUIET_SETTLED
    assert row[topics.IDEA_WHY_FIELD] == "ask if he's been at it a while"
    #: The worked topic's item carries both; its name is its record's question.
    for n, work in enumerate(("he was at the keyboard from nine without a break",
                              "the lamp went off at two and the chair turned away"), 1):
        assert topics.note_work(store, key, work, kind=topics.KIND_DETAIL,
                                now=1_000_000.0 + n, pass_id=f"p{n}") == topics.STATE_WORK
    (item,) = topics.agenda_items(store, now=1_000_010.0)
    assert item.best_moment == agenda.MOMENT_QUIET_SETTLED
    assert item.why == "ask if he's been at it a while"


@pytest.mark.parametrize("subject,line,name,moment", [
    ("noticed", "noticed | Whether the stack of paper was the bank's mail.",
     "Whether the stack of paper was the bank's mail.", "noticed"),
    ("any", "any | The flip up into falsetto on fix you.",
     "The flip up into falsetto on fix you.", "any"),
    ("music", "music | Atlas Sound's Octoberland", "music: Atlas Sound's Octoberland", ""),
    ("his work", "his work | next time he mentions being deep in it, ask what it is",
     "his work", ""),
    ("say hello", "say hello", "say hello", ""),
])
def test_the_name_is_everything_before_the_bar_save_a_moment_in_its_slot(
        subject, line, name, moment):
    got, got_moment, _why = il.idea_parts(subject, line)
    assert (got, got_moment) == (name, moment)


def test_none_of_664s_idea_lines_is_named_with_its_routing():
    """664's 31 IDEA names, verbatim, each through the new naming."""
    rows = _664("inner_life IDEA")
    assert len(rows) == 31
    for r in rows:
        line = r["name"]
        subject = line.partition("|")[0].strip()
        name, _moment, _why = il.idea_parts(subject, line)
        assert "|" not in name, line
        assert name.split(" ", 1)[0].lower().strip(" -:") not in agenda.RAISE_MOMENTS, line
        assert not name.lower().startswith("next time"), line


def test_a_topic_with_no_idea_routing_is_offered_as_before(store):
    row = {"question": "a worked thought", "status": "open"}
    assert topics.idea_routing(row) == (agenda.MOMENT_ATTENTIVE, topics.ORIGIN)


def test_a_record_noted_twice_is_never_stamped(store):
    """Nothing minted is rewritten: a record another note made keeps its own."""
    key = "curiosity.a-record-noted-twice"
    store.set("state", key, {"json": {"question": "a record noted twice", "times": 2,
                                      "status": "open"}}, writer="test")
    assert topics.stamp_idea(store, key, moment="noticed", why="later") is False
    assert topics.IDEA_WHY_FIELD not in _rows(store, key)[key]


def test_the_frame_asks_for_the_thing_as_one_sentence_it_could_say_to_him():
    """Planning's ruling: a bare noun phrase is vague (664 rule 4). The slot
    asks for ONE sentence; the parser still takes all before the bar."""
    assert ("IDEA <the thing you want to raise, as ONE sentence you could say to "
            "him> | <moment>") in il.FRAME
    _r, effects, _p, _t = il.deliver.parse_output(
        "IDEA Ask whether the display cycles on its own | noticed",
        effect_re=il.deliver.INNER_LIFE_RE)
    (e,) = effects
    assert il.idea_parts(e["subject"], e["text"])[:2] == (
        "Ask whether the display cycles on its own", "noticed")


# --------------------------------------- (3) a page card by its display name


@pytest.mark.parametrize("name,names,shown", [
    ("speaker_1", [], "someone"),
    ("my_curiosity", [], "my curiosity"),
    ("activity-talking-phone", [], "talking phone"),
    ("my_curiosity", ["Ryan's screen saver"], "Ryan's screen saver"),
    ("Audi TT", [], "Audi TT"),
    ("Allison's presence", [], "Allison's presence"),
])
def test_a_page_is_named_by_its_display_name_never_its_id(name, names, shown):
    """MUTATION: return `page.get('name')` from `display_name`."""
    assert page_cards.display_name({"name": name, "names": names}) == shown


def test_a_gap_written_as_a_question_is_that_question():
    page = {"name": "my_curiosity"}
    gap = "What is the screen saver showing, photos or art?"
    assert page_cards.question_for(page, gap) == (
        "About my curiosity: What is the screen saver showing, photos or art?")
    assert page_cards.question_for(page, gap, to_him=True) == (
        "What is the screen saver showing, photos or art?")
    #: A statement from a card written before keeps the old frame, by its
    #: display name.
    assert page_cards.question_for({"name": "speaker_1"}, "Their name.") == (
        "About someone: Their name.")
    for r in _664("page cards"):
        assert pursuit.is_question(r["name"]) is False


def test_the_writer_asks_each_gap_as_one_question_to_him():
    assert "each written as ONE plain question you could ask him" in page_cards.SYSTEM
    assert "never as a statement of what is not known" in page_cards.SYSTEM
    assert "plain lines of what is not known" not in page_cards.SYSTEM


def test_a_gap_armed_before_keeps_its_own_words(store):
    """Nothing minted is rewritten: a page whose name was an id when its gap
    was armed is re-armed on the same row, never re-spelled onto a second.
    MUTATION: drop the `before.get("question")` line in `arm_missing`."""
    now = 1_000_000.0
    page = pages.empty_page("my-curiosity", name="my_curiosity")
    page["missing"] = ["The specific content of the graphics."]
    old = "About my_curiosity: The specific content of the graphics."
    made = curiosity.add(store, old, now=now, resolve_via=page_cards.ROUTE_LOOKUP,
                         origin=page_cards.ASK_ORIGIN)
    lid = page_cards.kid(page["missing"][0])
    page["asks"] = {lid: {"key": made["key"], "route": page_cards.ROUTE_LOOKUP,
                          "line": page["missing"][0], "question": old, "status": "open",
                          "n": 1}}
    page_cards.arm_missing(store, page, now=now + 60.0)
    assert list(_rows(store, "curiosity.")) == [made["key"]]
    assert page["asks"][lid]["question"] == old


# ----------------------------------------- (5) one entry per record


KEY = "curiosity.does-he-play-the-guitar-on-the-wall"


def _both(at: float) -> dict:
    state = agenda.empty_state()
    agenda.add(state, agenda.Item(subject=KEY, origin=topics.ORIGIN,
                                  best_moment=agenda.MOMENT_ATTENTIVE, value_asked=5.0,
                                  why=topics.ORIGIN, store_key=KEY, family=KEY), now=at)
    agenda.add(state, agenda.Item(subject=KEY, origin=pursuit.ORIGIN, target=HIM,
                                  best_moment=agenda.MOMENT_ANY, why=pursuit.ORIGIN,
                                  store_key=KEY, family=KEY), now=at)
    return state


def test_one_record_offered_twice_is_one_entry_at_the_decider():
    """664: 19 records offered at once as a topic and an asked item.
    MUTATION: return "" for `DUE_SAME_RECORD` and both are due."""
    at = 1_000_000.0
    state = _both(at)
    assert len(state["items"]) == 2
    for moment in agenda.RAISE_MOMENTS:
        due = agenda.due(state, now=at + 1, moment=moment, present=[HIM])
        assert len([r for r in due if r.get("store_key") == KEY]) == 1, moment
    rows, passed = agenda.raisable_now(state, now=at + 1, present=[HIM])
    assert [r["origin"] for r in rows if r.get("store_key") == KEY] == [pursuit.ORIGIN]
    assert passed.get(agenda.DUE_SAME_RECORD) == 1, passed
    (topic_row,) = [r for r in state["items"] if r["origin"] == topics.ORIGIN]
    assert agenda.due_refusal(state, topic_row, now=at + 1, moment=agenda.MOMENT_ATTENTIVE,
                              present=[HIM]) == agenda.DUE_SAME_RECORD
    #: Both stay on the list as they were made.
    assert len(state["items"]) == 2


def test_when_the_winner_is_not_due_the_other_entry_is():
    """One entry, not none: with him absent the asked item is not due, so the
    topic item (to the room) is the record's entry."""
    at = 1_000_000.0
    due = agenda.due(_both(at), now=at + 1, moment=agenda.MOMENT_ATTENTIVE, present=[])
    assert [r["origin"] for r in due if r.get("store_key") == KEY] == [topics.ORIGIN]


def test_the_ranks_spelling_of_the_asked_origin_is_pursuits():
    assert agenda.ASKED_ORIGIN == pursuit.ORIGIN
    assert topics.ORIGIN in agenda.RECORD_ORIGINS == (topics.ORIGIN, pursuit.ORIGIN)


FOUND_1 = ("Matte sleeves hold static because the plastic is an insulator. A dry wipe "
           "clears it, one page said.")
FOUND_2 = "Dragon Shield's matte line has a dual-matte version that sheds dust better."
#: 664/697's replay: two first sentences the first build took for names. A
#: 200-character sentence is not a name (planning's ruling on 697 A).
CYCLING = ("The cycling content is most likely a widget-style dashboard rather than a "
           "Windows screensaver: such apps offer clock, countdown, slideshow, artwork and "
           "video as modes on one display")
RACIAL_LAWS = ("For the Mussolini side of the comparison I have the record: the Racial Laws "
               "took effect 11 Nov 1938 (Corriere della Sera front page that day)")
SHORT = "the cycling dashboard is a widget app, not a screensaver"


def _goal(store, at: float) -> dict:
    state = goals.load(store)
    goal = goals.mint(state, title=MTG, now=at,
                      next_step="Look up why matte sleeves attract dust online, "
                                "before he next sleeves cards.")
    goals.save(store, state, now=at)
    return goal


def _finding_items(store, at: float) -> list[dict]:
    return [r for r in agenda.load(store, now=at)["items"]
            if str(r.get("store_key") or "").startswith(goals.FINDING_KEY_PREFIX)]


def _lookup(store, at: float, goal: dict, found_name: str | None) -> dict:
    got = {"run_id": "r-697", "found": [
        {"kind": "DETAIL", "key": "k", "text": FOUND_1, "source": SOURCE}]}
    if found_name is not None:
        got["found_name"] = found_name
    out = goals.record_lookup(store, goal["id"], got, now=at)
    assert out["advanced"], out
    live = goals.find(goals.load(store), goal["id"])
    (kept,) = live[goals.FINDINGS_FIELD]
    return {"live": live, "kept": kept, "rows": _finding_items(store, at)}


def test_a_finding_is_named_by_the_short_name_its_reading_pass_wrote(store):
    """664: "finding of goal: explore ryan's definition of my inner life" on
    six items. MUTATION: put `f"found {n} {title}"` back in `finding_item`."""
    at = seeded_wall(store)
    got = _lookup(store, at, _goal(store, at), "matte sleeves hold static; a dry wipe clears it")
    kept, (row,) = got["kept"], got["rows"]
    assert kept[goals.FINDING_NAME_FIELD] == "matte sleeves hold static; a dry wipe clears it"
    item = goals.finding_item(got["live"], kept, now=at)
    assert item.subject == kept[goals.FINDING_NAME_FIELD]
    assert row["id"] == item.ident() and row["subject"] == item.as_row(now=at)["subject"]
    #: The finding's text is untouched: it is still what is said.
    assert kept["text"].startswith(FOUND_1)


@pytest.mark.parametrize("found_name", [CYCLING, RACIAL_LAWS, "", None, "   ", "..."])
def test_a_long_or_missing_name_is_the_goals_subject_and_what_i_found(store, found_name):
    """A first sentence of 200 characters is NOT a name; nor is nothing.
    MUTATION: drop the word bound in `finding_name` and the long ones pass."""
    at = seeded_wall(store)
    got = _lookup(store, at, _goal(store, at), found_name)
    assert got["kept"][goals.FINDING_NAME_FIELD] == f"{MTG}: what I found"


def test_the_name_is_validated_at_the_boundary():
    goal = {"title": MTG}
    assert goals.finding_name({"found_name": SHORT}, goal) == SHORT
    assert len(SHORT.split()) <= goals.FINDING_NAME_WORDS
    assert goals.finding_name({"found_name": CYCLING}, goal) == f"{MTG}: what I found"
    assert goals.finding_name({"found_name": RACIAL_LAWS}, goal) == f"{MTG}: what I found"
    assert goals.finding_name(None, goal) == f"{MTG}: what I found"


def test_the_reading_pass_is_asked_for_the_name_in_its_existing_call(store):
    """The step it is handed asks for one FOUND line; the pass's own parser
    reads it, and the last one wins."""
    from brain.mind_loop import deliver

    at = seeded_wall(store)
    goal = _goal(store, at)
    step = goals.lookup_step(store, goal["id"])
    assert step is not None and step["topic"].endswith(goals.FOUND_ASK)
    assert f"at most {goals.FINDING_NAME_WORDS} words" in goals.FOUND_ASK
    text = ("DETAIL k | a thing | https://example.org\nFOUND a first try\n"
            f"FOUND: **{SHORT}**")
    assert deliver.parse_found_name(text) == SHORT
    assert deliver.parse_found_name("DETAIL k | a thing | turn 4") == ""


def test_a_finding_kept_before_keeps_the_subject_it_was_offered_under():
    """Nothing minted is rewritten: its item's ident is unchanged."""
    goal = {"id": "g1", "title": MTG}
    item = goals.finding_item(goal, {"n": 2, "text": FOUND_2, "at": "x"})
    assert item.subject == f"found 2 {MTG}"
    named = goals.finding_item(goal, {"n": 2, "text": FOUND_2,
                                      goals.FINDING_NAME_FIELD: SHORT})
    assert named.subject == SHORT and named.store_key == item.store_key
