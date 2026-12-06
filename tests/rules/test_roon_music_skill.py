"""Tasks 290 step 3 and 293: one call from a query to a playing track.

**THE PAGES BELOW ARE MEASURED, NOT INVENTED.** Every level fixture in this
file is transcribed from results 290 section 2.7 -- gx10-1's
`bench/290/gx10-1/probe_play_walk.py` run read-only against Ryan's own core
on 2026-10-26, three runs agreeing item for item, run 3 clean with 0 retries
and every browse and load answered. That is the only reading of this surface
anyone has, and this box has no core: a fixture written from a design read
of Roon's API is what 221 shipped and what 290 found out about.

**AND THE ONE SHAPE THESE FIXTURES CANNOT CARRY IS THE ALBUM'S ACTIONS.**
The probe stopped at the album's level-2 `list` by its own hard line, so
everything below it is ABSENT from the record (results 290 section 2.10) --
not empty, not zero. `ALBUM_LEVEL_2` ends where the measurement ends and the
arms below assert a legible refusal there rather than inventing a level 3.

The fake is `GeneratedRoonApi` from `test_roon_adapter_against_the_library`:
generated from the installed `RoonApi`, refusing any browse field Roon's own
API description does not carry, so an arm here cannot pass over a call the
library does not have or a request a core would ignore.
"""

from __future__ import annotations

import ast
import asyncio
import inspect
import pathlib
import textwrap

import pytest
from brain.integrations import roon
from brain.integrations.base import ERROR_CHARS, IntegrationStatus

from .test_roon_adapter_against_the_library import (
    GeneratedRoonApi,
    _items,
    adapter,
)

# ------------------------------------------------- the measured pages (2.7)

#: Level 0, the search page: six items, 6 of 6 hint `list`.
SEARCH_PAGE = _items(
    {"title": "Ninajirachi", "subtitle": "2 Albums", "item_key": "promo",
     "hint": "list"},
    {"title": "Artists", "item_key": "cat-artist", "hint": "list"},
    {"title": "Albums", "subtitle": "43 Results", "item_key": "cat-album",
     "hint": "list"},
    {"title": "Composers", "item_key": "cat-comp", "hint": "list"},
    {"title": "Tracks", "subtitle": "43 Results", "item_key": "cat-track",
     "hint": "list"},
    {"title": "Works", "item_key": "cat-works", "hint": "list"})

#: Level 1 under `Tracks`: 43 of 43 hint `action_list`. The first three are
#: the core's, the rest of the level is not what these arms are about.
TRACKS_LEVEL_1 = _items(
    {"title": "London Song", "subtitle": "Ninajirachi", "item_key": "t1",
     "hint": "action_list"},
    {"title": "Delete", "subtitle": "Ninajirachi", "item_key": "t2",
     "hint": "action_list"},
    {"title": "iPod Touch", "subtitle": "Ninajirachi", "item_key": "t3",
     "hint": "action_list"})

#: Level 2 under the first track: count 1, and the ONE item is the track
#: again. **This is the extra level no design read predicted.**
TRACK_LEVEL_2 = _items(
    {"title": "London Song", "subtitle": "Ninajirachi", "item_key": "t1r",
     "hint": "action_list"})

#: Level 3: 4 of 4 hint `action`, in the order the core gave them.
TRACK_ACTIONS = _items(
    {"title": "Play Now", "item_key": "a-now", "hint": "action"},
    {"title": "Add Next", "item_key": "a-next", "hint": "action"},
    {"title": "Queue", "item_key": "a-queue", "hint": "action"},
    {"title": "Start Radio", "item_key": "a-radio", "hint": "action"})

#: Level 1 under `Albums`: 43 of 43 hint `list`.
ALBUMS_LEVEL_1 = _items(
    {"title": "I Love My Computer", "subtitle": "Ninajirachi",
     "item_key": "al1", "hint": "list"},
    {"title": "girl EDM (disc 1)", "subtitle": "Ninajirachi",
     "item_key": "al2", "hint": "list"},
    {"title": "WannaCry", "subtitle": "Ninajirachi", "item_key": "al3",
     "hint": "list"})

#: Level 2 under the first album: count 1, the album again, **hint `list`**.
#: WHAT IS BELOW THIS IS ABSENT FROM THE RECORD.
ALBUM_LEVEL_2 = _items(
    {"title": "I Love My Computer", "subtitle": "Ninajirachi",
     "item_key": "al1r", "hint": "list"})


def track_api(*, script=None, extra_loads=()):
    """A core answering results 290's measured TRACK walk, end to end."""
    return GeneratedRoonApi(
        script=script,
        loads=[SEARCH_PAGE, TRACKS_LEVEL_1, TRACK_LEVEL_2, TRACK_ACTIONS,
               *extra_loads])


def album_api(*, script=None):
    """A core answering the measured ALBUM walk, which stops at level 2."""
    return GeneratedRoonApi(
        script=script, loads=[SEARCH_PAGE, ALBUMS_LEVEL_1, ALBUM_LEVEL_2])


def browsed_keys(api):
    return [o.get("item_key") for o in api.browsed()]


def code_of(fn):
    """A function's CODE, with its docstring and comments removed.

    **A SOURCE ASSERTION THAT READS THE PROSE IS NOT READING THE CODE.** 287's
    pin on `play_key` is `"read_twice" not in inspect.getsource(...)`, and a
    docstring explaining why the re-reader is kept out trips it -- a false red
    that a later author fixes by deleting the explanation. These pins parse
    the function and unparse its body instead, so they answer "does this code
    call it" and nothing else.
    """
    tree = ast.parse(textwrap.dedent(inspect.getsource(fn))).body[0]
    body = list(tree.body)
    if (body and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)):
        body = body[1:]
    return "\n".join(ast.unparse(node) for node in body)


# --------------------------------------------------- 293: the one-call play


def test_THE_WALK_THE_CORE_MEASURED_REACHES_Play_Now_IN_ONE_CALL():
    """**293, and it is the parity brief 215 named and 221 lost.**

    One adapter call: the search in a fresh session, the `Tracks` heading,
    the first result, the repeat level the core inserts, the actions, and
    `Play Now` fired. What the model used to do in four tool calls around a
    key that could go stale between two of them (results 290 section 1.5:
    nine calls, the cap spent, no music).
    """
    api = track_api()
    got = adapter(api).play_music("Kitchen", "Ninajirachi", "track")

    assert got["title"] == "London Song" and got["subtitle"] == "Ninajirachi"
    assert got["action"] == "Play Now"
    assert got["action_state"] == roon.ACTION_CONFIRMED
    #: The browse order IS the walk: search root, `Tracks`, the track, the
    #: repeat, `Play Now`. The last one is the play.
    assert browsed_keys(api) == [None, "cat-track", "t1", "t1r", "a-now"]
    assert all(o["hierarchy"] == "search" for o in api.browsed())
    assert not any(n == "play_media" for n, _ in api.calls)


def test_THE_CHOSEN_TITLE_AND_SUBTITLE_COME_BACK_SO_THE_ROBOT_CAN_SAY_THEM():
    """Brief 293 step 1 asks for them by name, and the reason is results 290
    section 1.5: the robot said "Found them. Starting it." and nothing
    started. A play that reports WHAT it started can be contradicted."""
    got = adapter(track_api()).play_music("Kitchen", "Ninajirachi", "track")
    #: `say` joined them with 293's album leg: the title is the record's and
    #: these are the robot's, because an artist plays by `Shuffle` and a
    #: reply that calls that "playing" is wrong in the one way he noticed.
    assert set(got) == {"title", "subtitle", "action", "action_state",
                        roon.SAY_KEY}
    assert got["title"] and got["action_state"] in roon.ACTION_STATES
    assert got[roon.SAY_KEY] == "playing London Song"


@pytest.mark.parametrize("action,key", [("Play Now", "a-now"),
                                        ("Queue", "a-queue"),
                                        ("Start Radio", "a-radio"),
                                        ("add next", "a-next")])
def test_THE_ACTION_IS_CHOSEN_BY_TITLE_AND_NEVER_BY_POSITION(action, key):
    """**`Play Now` was at index 0 in all three of gx10-1's runs**, so a
    positional pick would be green today and would play `Add Next` the first
    day a core orders them differently -- the fault 221 took out of the zone
    pick, back one level down. Matched case-insensitively like every other
    title on this surface."""
    api = track_api()
    got = adapter(api).play_music("Kitchen", "Ninajirachi", "track", action)
    assert browsed_keys(api)[-1] == key
    assert got["action"] in roon.ACTION_TITLES_OBSERVED


def test_AN_ACTION_THE_CORE_DID_NOT_OFFER_IS_action_missing_AND_FIRES_NOTHING():
    api = GeneratedRoonApi(loads=[
        SEARCH_PAGE, TRACKS_LEVEL_1, TRACK_LEVEL_2,
        _items({"title": "Play Now", "item_key": "a-now", "hint": "action"})])
    with pytest.raises(roon.ActionMissingError) as caught:
        adapter(api).play_music("Kitchen", "Ninajirachi", "track", "Queue")
    #: The refusal names the page, hints included, because the hint is the
    #: whole question (results 290 section 2.7).
    assert "'Play Now' (hint 'action')" in str(caught.value)
    assert roon._refusal(caught.value)["reason"] == roon.REASON_ACTION_MISSING
    assert browsed_keys(api)[-1] == "t1r", "nothing was fired"


# ------------------------------- the album, whose level is ABSENT (2.8/2.10)


def test_THE_ALBUM_STOPS_WHERE_THE_RECORD_STOPS_AND_SAYS_WHAT_IT_SAW():
    """**RYAN'S OWN CASE, AND THE FIX IS NOT TO GUESS THE NEXT LEVEL.**

    Results 290 section 2.8: his two keys were album keys, `play_key` refused
    them "not playable here ... hint 'list'", and it would have on a healthy
    socket too. 2.10: what an album offers below that repeat is ABSENT --
    the probe never asked. So the walk descends the repeat (which is the
    measured shape and is read-only navigation) and refuses the moment the
    page stops being one, naming every title and hint it did offer.

    **THE REFUSAL IS THE INSTRUMENT.** 2.10 asks for a two-line probe change
    to capture that page; this captures it on the live robot instead, in the
    error string and so on the `tool_call` row, the first time he asks for an
    album. Nothing is browsed below the repeat, so nothing plays by accident.
    """
    api = album_api()
    with pytest.raises(roon.ActionMissingError) as caught:
        adapter(api).play_music("Kitchen", "Ninajirachi", "album")

    #: The core's level 3 here is an ANSWERED EMPTY page -- one of the two
    #: shapes 2.10 says it could be, and the one this fake gives when the
    #: measurement runs out. The refusal names the album it stopped under.
    message = str(caught.value)
    assert "I Love My Computer" in message and "(nothing)" in message
    #: It descended the repeat and then stopped: `al1` (the album), `al1r`
    #: (the repeat), and no fourth browse.
    assert browsed_keys(api) == [None, "cat-album", "al1", "al1r"]
    assert roon._refusal(caught.value)["reason"] == roon.REASON_ACTION_MISSING


def test_A_LEVEL_THAT_IS_NOT_THE_MEASURED_REPEAT_IS_NEVER_ENTERED():
    """**A TRACK LIST UNDER AN ALBUM WOULD PLAY THE WRONG THING.** Results
    290 section 2.10 point 3 names it as a live possibility: if the album's
    next level is its tracks, entering the first one and playing it answers
    "play the album" with one song. The descent rule is the measured shape --
    one item, repeating the item just entered -- so a level of three
    different titles refuses instead of picking one."""
    api = GeneratedRoonApi(loads=[
        SEARCH_PAGE, ALBUMS_LEVEL_1, ALBUM_LEVEL_2, TRACKS_LEVEL_1])
    with pytest.raises(roon.ActionMissingError) as caught:
        adapter(api).play_music("Kitchen", "Ninajirachi", "album")
    assert "London Song" in str(caught.value)
    assert browsed_keys(api) == [None, "cat-album", "al1", "al1r"]


def test_THE_DESCENT_IS_BOUNDED_AND_THE_BOUND_IS_DERIVED_FROM_THE_RECORD():
    """A core that repeats forever gets a refusal, not an unbounded walk.

    `PLAY_DESCENT_MAX` is 2 (the measured track depth, results 290 section
    2.7) plus the two further levels 2.10 enumerates for an album, and
    nothing in the record says there are more.
    """
    forever = _items({"title": "London Song", "item_key": "same",
                      "hint": "action_list"})
    api = GeneratedRoonApi(loads=[SEARCH_PAGE, TRACKS_LEVEL_1] +
                           [forever] * 12)
    with pytest.raises(roon.ActionMissingError) as caught:
        adapter(api).play_music("Kitchen", "Ninajirachi", "track")
    assert "descents" in str(caught.value)
    assert roon.PLAY_DESCENT_MAX == 4
    #: The search's two browses plus exactly `PLAY_DESCENT_MAX` descents.
    assert len(api.browsed()) == 2 + roon.PLAY_DESCENT_MAX


# ------------------------------ 287 against 293: one call, no re-issued play


def test_EVERY_READ_IN_THE_ONE_CALL_IS_READ_TWICE_AND_THE_ACTION_IS_NOT():
    """**THE TENSION BRIEF 293 CREATES, RESOLVED IN THE CODE.**

    Collapsing four tool calls into one does not relax 287: a read that
    expires inside this call has no tool call left to re-issue it, so
    re-reading matters MORE here, and the action still gets exactly one
    request because re-issuing it could be a second play.

    The descent's browse is handed a `None` first and the walk recovers;
    the action's browse is handed one and the walk does NOT ask again.
    """
    #: `script` feeds `browse_browse` in order: search root, the heading,
    #: the track (None, then the retry's answer), the repeat, the action.
    api = track_api(script=[{"list": {"count": 6}}, {"list": {"count": 43}},
                            None, {"list": {"count": 1}},
                            {"list": {"count": 1}}, {"list": {"count": 4}}])
    marks = roon.BrowseMarks()
    got = adapter(api).play_music("Kitchen", "Ninajirachi", "track",
                                  marks=marks)
    assert got["action_state"] == roon.ACTION_CONFIRMED
    assert marks.retries == 1 and marks.abandoned == 0
    assert marks.row()[roon.BROWSE_STATE_KEY] == roon.BROWSE_RETRIED
    #: The retry is a SECOND REQUEST for the same item, so `t1` appears
    #: twice and the walk did not advance between them.
    assert browsed_keys(api) == [None, "cat-track", "t1", "t1", "t1r", "a-now"]


def test_THE_ACTION_IS_ISSUED_ONCE_EVEN_WHEN_THE_CORE_DOES_NOT_ANSWER_IT():
    """**AN AMBIGUOUS PLAY IS WORSE THAN A SLOW ONE.** If the first attempt
    reached the core and only the answer was lost, a second request plays it
    twice. Exactly one browse of the action key, and the refusal says the
    core may already be playing rather than claiming either way."""
    api = track_api(script=[{"list": {}}, {"list": {}}, {"list": {}},
                            {"list": {}}, None])
    with pytest.raises(roon.PlayUnconfirmedError) as caught:
        adapter(api).play_music("Kitchen", "Ninajirachi", "track")
    assert browsed_keys(api).count("a-now") == 1
    assert roon._refusal(caught.value)["reason"] == roon.REASON_PLAY_UNCONFIRMED
    assert "may be playing" in str(caught.value)


def test_fire_action_IS_THE_ONLY_PLACE_AN_ACTION_IS_BROWSED_AND_IT_NEVER_RE_READS():
    """287's source assertion, pointed at 293's new path.

    `play_music` must not browse at all in its own body -- the reads go
    through the walk and the one write goes through `fire_action`, which is
    the single function a later edit would have to change to re-issue a play.
    """
    fire = code_of(roon.fire_action)
    assert "read_twice" not in fire
    assert fire.count("call(") == 1, "one request, and only one"

    body = code_of(roon.RoonAdapter.play_music)
    assert "browse_browse" not in body
    assert "fire_action" not in body, "it fires through _fire, which latches"

    walk = code_of(roon.RoonAdapter.walk_to_actions)
    assert "fire_action" not in walk

    #: AND THE PIN IS SEEN TO FAIL: a function that does re-read trips it.
    assert "read_twice" in code_of(roon.RoonAdapter.walk_to_actions)
    assert "read_twice" not in code_of(roon.RoonAdapter.play_key), (
        "287's carve-out is scoped to the whole key walk")


def test_THE_STALE_KEY_CASE_IS_NOT_REACHABLE_FROM_THE_ONE_CALL_PATH():
    """**THE KEY NEVER LEAVES THE CALL.** 221's refusal exists because a key
    the model held across tool calls can be invalidated by the next search;
    inside one call nothing else can search this zone, so the generation the
    walk uses is always the current one. Two one-call plays in a row both
    work, where a key held across the second search would be refused."""
    api = track_api(extra_loads=[SEARCH_PAGE, TRACKS_LEVEL_1, TRACK_LEVEL_2,
                                 TRACK_ACTIONS])
    a = adapter(api)
    assert a.play_music("Kitchen", "Ninajirachi", "track")["action_state"]
    a.now_playing("Kitchen")
    assert a.play_music("Kitchen", "Ninajirachi", "track")["action_state"]

    #: The control: the two-call shape IS still refused, so the arm above is
    #: about the one-call path and not about the refusal having gone away.
    api2 = GeneratedRoonApi(loads=[SEARCH_PAGE, TRACKS_LEVEL_1,
                                   SEARCH_PAGE, TRACKS_LEVEL_1])
    b = adapter(api2)
    (first,) = b.search("Kitchen", "Ninajirachi", "track", 1)
    b.search("Kitchen", "Ninajirachi", "track", 1)
    with pytest.raises(roon.StaleKeyError):
        b.play_key("Kitchen", first["key"])


# ------------------------------------------- the latch, and the three states


def test_AN_UNCONFIRMED_PLAY_LATCHES_THE_ZONE_AND_A_READ_CLEARS_IT():
    """**DESIGNED FOR THE DISTINCTION, NOT HOPING.** After an action the
    core did not answer, the robot cannot tell "it never arrived" from "it
    arrived and played". The latch does not answer that; it stops the robot
    answering it by sending the same play again, and sends the question to
    the read that can inform it."""
    a = adapter(track_api(script=[{"l": 1}, {"l": 1}, {"l": 1}, {"l": 1},
                                  None]))
    with pytest.raises(roon.PlayUnconfirmedError):
        a.play_music("Kitchen", "Ninajirachi", "track")

    #: Held: the second play refuses BEFORE any browse.
    api2 = track_api()
    a._api = api2
    with pytest.raises(roon.PlayUnconfirmedError) as caught:
        a.play_music("Kitchen", "Ninajirachi", "track")
    assert api2.calls == [], "the latch refuses before it touches the core"
    assert "check before sending it again" in str(caught.value)

    #: `play_key` into the same zone is held too: a second route is still a
    #: second play.
    with pytest.raises(roon.PlayUnconfirmedError):
        a.play_key("Kitchen", "search:1:t1")

    #: And the read clears it.
    a.now_playing("Kitchen")
    assert a.play_music("Kitchen", "Ninajirachi", "track")["action_state"] == (
        roon.ACTION_CONFIRMED)


def test_THE_LATCH_IS_PER_ZONE_AND_DOES_NOT_SILENCE_THE_WHOLE_HOUSE():
    api = GeneratedRoonApi(
        zones={"z1": {"display_name": "Kitchen", "outputs": [{"output_id": "o"}]},
               "z2": {"display_name": "Office", "outputs": [{"output_id": "p"}]}},
        script=[{"l": 1}, {"l": 1}, {"l": 1}, {"l": 1}, None],
        loads=[SEARCH_PAGE, TRACKS_LEVEL_1, TRACK_LEVEL_2, TRACK_ACTIONS,
               SEARCH_PAGE, TRACKS_LEVEL_1, TRACK_LEVEL_2, TRACK_ACTIONS])
    a = adapter(api)
    with pytest.raises(roon.PlayUnconfirmedError):
        a.play_music("Kitchen", "Ninajirachi", "track")
    assert a.play_music("Office", "Ninajirachi", "track")["action_state"] == (
        roon.ACTION_CONFIRMED)


def test_A_CONFIRMED_PLAY_LEAVES_NO_LATCH_BEHIND():
    """A latch that armed on every play would refuse the second song of the
    evening. Driven because the clearing branch is the one a mutation would
    delete silently."""
    a = adapter(track_api())
    a.play_music("Kitchen", "Ninajirachi", "track")
    assert a._unconfirmed == {}


# ------------------- 290 step 3: `library` was the wrong name at three sites


def test_A_DEAD_SOCKET_AT_play_key_S_BROWSE_IS_A_timeout_AND_NOT_library():
    """**RESULTS 290 SECTION 1.3, HOLE 1.** `api.browse_browse(opts)`'s
    return value was discarded, so a `None` -- the library abandoning its
    poll -- passed unseen and the load after it read whatever level was on
    the stack. Rows 1033 and 1034 reached Ryan as `reason: library`, "the
    core loaded nothing", which is our slug for a Roon-layer fault and reads
    as his library being empty."""
    api = GeneratedRoonApi(script=[{"list": {}}, {"list": {}}, None],
                           loads=[SEARCH_PAGE, TRACKS_LEVEL_1])
    a = adapter(api)
    (found,) = a.search("Kitchen", "Ninajirachi", "track", 1)
    with pytest.raises(roon.BrowseTimeoutError) as caught:
        a.play_key("Kitchen", found["key"])
    assert roon._refusal(caught.value)["reason"] == roon.REASON_TIMEOUT


def test_A_DEAD_SOCKET_AT_play_key_S_LOAD_IS_A_timeout_TOO():
    """**HOLE 2: `_load` dropped `_load_page`'s `answered` on the floor.**
    `_load_page` returns the pair precisely to keep "the core said nothing"
    apart from "the core said nothing was there"; every `play_key` load went
    through the wrapper that threw the flag away."""
    api = GeneratedRoonApi(loads=[SEARCH_PAGE, TRACKS_LEVEL_1, None, None])
    a = adapter(api)
    (found,) = a.search("Kitchen", "Ninajirachi", "track", 1)
    with pytest.raises(roon.BrowseTimeoutError) as caught:
        a.play_key("Kitchen", found["key"])
    assert roon._refusal(caught.value)["reason"] == roon.REASON_TIMEOUT


def test_AN_ANSWERED_EMPTY_LEVEL_AT_play_key_IS_STILL_NOT_A_TIMEOUT():
    """The positive control for the two arms above: the flag separates two
    readings and both must survive. An answered empty page is a real and
    different thing from silence, and calling it a timeout would be the same
    conflation pointing the other way."""
    api = GeneratedRoonApi(loads=[SEARCH_PAGE, TRACKS_LEVEL_1, _items()])
    a = adapter(api)
    (found,) = a.search("Kitchen", "Ninajirachi", "track", 1)
    with pytest.raises(roon.NoResultsError) as caught:
        a.play_key("Kitchen", found["key"])
    assert roon._refusal(caught.value)["reason"] == roon.REASON_NO_RESULTS


def test_A_DEAD_SOCKET_ON_THE_SEARCHS_RESULTS_LOAD_IS_A_timeout_NOT_AN_OK():
    """**THE FOURTH SITE, FOUND WHILE FIXING THE THIRD.** `search` checked
    the CATEGORY page's `answered` and then loaded the results themselves
    through the unchecked wrapper, so two abandoned polls on that last load
    returned `[]` and the tool answered `ok: true, results: []`. "We stopped
    listening" reported as "your library has nothing", one line below the
    three-way split 256 built to stop exactly that."""
    api = GeneratedRoonApi(loads=[SEARCH_PAGE, None, None])
    with pytest.raises(roon.BrowseTimeoutError) as caught:
        adapter(api).search("Kitchen", "Ninajirachi", "track", 5)
    assert roon._refusal(caught.value)["reason"] == roon.REASON_TIMEOUT


def test_THE_INSTRUMENT_IS_SEEN_TO_FAIL_THE_OLD_WAY_FIRST():
    """**THE PRE-FIX BEHAVIOUR, DRIVEN.** `_load_page` is unchanged and still
    returns the pair; what was wrong was the wrapper that dropped it. Shown
    here so the three arms above are known to be testing the drop and not
    some other property: the same inputs through the old expression give
    `[]`, which is what every caller downstream saw."""
    api = GeneratedRoonApi(loads=[None, None])
    items, answered = roon.RoonAdapter._load_page(
        api, {"hierarchy": "search", "offset": 0, "count": 1}, None)
    assert (items, answered) == ([], False)
    #: The old `_load` was `return cls._load_page(...)[0]`.
    assert (items, answered)[0] == []
    #: And the wrapper that did that is gone rather than left beside the
    #: checked one, so no later caller can pick the quiet one by accident.
    assert not hasattr(roon.RoonAdapter, "_load")


def test_play_key_NO_LONGER_ANSWERS_True_FOR_AN_ACTION_THE_CORE_IGNORED():
    """293 reaches the key route too: `api.browse_browse(...); return True`
    said "done" whether or not anything had started."""
    api = GeneratedRoonApi(
        script=[{"l": 1}, {"l": 1}, {"l": 1}, {"l": 1}, None],
        loads=[SEARCH_PAGE, TRACKS_LEVEL_1, TRACK_LEVEL_2, TRACK_ACTIONS])
    a = adapter(api)
    (found,) = a.search("Kitchen", "Ninajirachi", "track", 1)
    with pytest.raises(roon.PlayUnconfirmedError):
        a.play_key("Kitchen", found["key"])


# ---------- 293's amendment: play_key by TITLE, and the page on the row


#: **ROW 1187'S PAGE, AS gx10-1 READ IT.** Ryan's turn r2807ffffddba,
#: `type: artist`, query "something good" (results 293's 11.1-11.13 parts,
#: 2026-10-29). Two actions and no `Play Now`, and it is a REAL absence: the
#: whole refusal was 129 characters against `base.ERROR_CHARS`'s 200, so the
#: planning session's first reading of it as a cut page was withdrawn at
#: 04:28Z along with "play-by-key fired Shuffle for an album". Nothing was
#: fired wrongly on his core; this page is the one an ARTIST offers.
ROW_1187_ARTIST_ACTIONS = _items(
    {"title": "Shuffle", "item_key": "a-shuffle", "hint": "action"},
    {"title": "Start Radio", "item_key": "a-radio", "hint": "action"})

#: Results 290 section 2.7's four titles in a DIFFERENT ORDER. The order is
#: pinned by nothing: `Play Now` sat at index 0 in all three of gx10-1's runs,
#: which is exactly why a positional pick was green on every page anyone has
#: read. This fixture is not a reading of a core, and does not claim to be --
#: it is the same measured titles, permuted, to ask what the code chooses on.
TRACK_ACTIONS_REORDERED = _items(
    {"title": "Start Radio", "item_key": "a-radio", "hint": "action"},
    {"title": "Queue", "item_key": "a-queue", "hint": "action"},
    {"title": "Play Now", "item_key": "a-now", "hint": "action"},
    {"title": "Add Next", "item_key": "a-next", "hint": "action"})

#: A level holding only titles that answer a DIFFERENT question from "play
#: it": the three `PLAY_ACTION_PREFERENCE` leaves alone.
NOTHING_THAT_PLAYS = _items(
    {"title": "Queue", "item_key": "a-queue", "hint": "action"},
    {"title": "Add Next", "item_key": "a-next", "hint": "action"},
    {"title": "Start Radio", "item_key": "a-radio", "hint": "action"})


def key_api(actions, *, script=None):
    """A core answering the key walk down to `actions`."""
    return GeneratedRoonApi(
        script=script,
        loads=[SEARCH_PAGE, TRACKS_LEVEL_1, TRACK_LEVEL_2, actions])


def played_by_key(api, marks=None):
    a = adapter(api)
    (found,) = a.search("Kitchen", "Ninajirachi", "track", 1)
    return a.play_key("Kitchen", found["key"], marks=marks)


def test_play_key_CHOOSES_ITS_ACTION_BY_TITLE_AND_NEVER_BY_POSITION():
    """**THE DEFECT, ON THE PRE-FIX SHAPE.** `play_key` ended on `items[0]`
    and fired whatever the core listed first. Driven here against the same
    four measured titles in another order: the positional pick takes
    `Start Radio` (`bench/293/gx10-2/prefix_positional_pick.py` runs exactly
    this against `git show HEAD:...roon.py` and prints it), and a title pick
    takes `Play Now` wherever the core put it.
    """
    api = key_api(TRACK_ACTIONS_REORDERED)
    assert played_by_key(api) is True
    assert browsed_keys(api)[-1] == "a-now", "fired by position, not title"
    #: The page's own first row, which the old code would have taken.
    assert TRACK_ACTIONS_REORDERED["items"][0]["item_key"] == "a-radio"


def test_AN_ARTISTS_PAGE_PLAYS_BY_Shuffle_AND_THE_ROW_SAYS_WHICH():
    """**ROW 1187'S PAGE IS NOT A BUG AND THE FIX MUST NOT BREAK IT.**

    An artist page offers `Shuffle` and `Start Radio` and nothing else, and
    the planning session's 04:28Z correction rules that shuffling IS what
    playing an artist means. So this still plays -- by TITLE now, through
    `PLAY_ACTION_PREFERENCE`, not because `Shuffle` happens to be first --
    and the marks row carries which action did it, which is the thing
    `{ok, zone, played}` could not say when row 1190 played `Harvest`.
    """
    api = key_api(ROW_1187_ARTIST_ACTIONS)
    marks = roon.BrowseMarks()
    assert played_by_key(api, marks) is True
    assert browsed_keys(api)[-1] == "a-shuffle"
    assert marks.row()[roon.ACTION_FIRED_KEY] == "Shuffle"
    #: And the page it chose from, whole, so the level is on record.
    assert marks.row()[roon.OFFERED_KEY] == [
        {"title": "Shuffle", "hint": "action"},
        {"title": "Start Radio", "hint": "action"}]


def test_THE_LEVELS_OWN_COUNT_RIDES_BESIDE_THE_PAGE_AND_None_IS_NOT_ZERO():
    """**A BOUNDED PAGE THAT CANNOT SAY IT WAS BOUNDED IS THE WRONG
    INSTRUMENT** (results 293's 11.5 part: the only complete reading of row
    1188's level in the record came from `roon_browse`'s `count 20`, not
    from the refusal built to capture it). The core states the level's own
    `list.count` on the browse `play_key` was already making and threw away.

    The fourth browse is the one into the action list; `offered_count` is
    its count, and a core that states none leaves `None` rather than 0 --
    `_level_count`'s own split, driven here so the field inherits it.
    """
    counted = key_api(ROW_1187_ARTIST_ACTIONS, script=[
        {"list": {"count": 6}}, {"list": {"count": 43}},
        {"list": {"count": 1}}, {"list": {"count": 2}}, {"list": {}}])
    marks = roon.BrowseMarks()
    assert played_by_key(counted, marks) is True
    assert marks.row()[roon.OFFERED_COUNT_KEY] == 2
    assert len(marks.row()[roon.OFFERED_KEY]) == 2

    #: The control: a core that says nothing about the count.
    silent = roon.BrowseMarks()
    assert played_by_key(key_api(ROW_1187_ARTIST_ACTIONS, script=[
        {"list": {}}, {"list": {}}, {"list": {}}, {"list": {}},
        {"list": {}}]), silent) is True
    assert silent.row()[roon.OFFERED_COUNT_KEY] is None
    assert silent.row()[roon.OFFERED_KEY] is not None, "the page is still there"


def test_NOTHING_ON_THE_LEVEL_THAT_PLAYS_IS_action_missing_AND_FIRES_NOTHING():
    """`Start Radio`, `Queue` and `Add Next` are never chosen unasked: each
    answers a different question from the one he asked, and reaching for the
    next plausible title is the guess that choosing by position was making
    silently. The refusal names the page and nothing is fired."""
    api = key_api(NOTHING_THAT_PLAYS)
    marks = roon.BrowseMarks()
    with pytest.raises(roon.ActionMissingError) as caught:
        played_by_key(api, marks)
    assert roon._refusal(caught.value)["reason"] == roon.REASON_ACTION_MISSING
    assert browsed_keys(api)[-1] == "t1r", "nothing was fired"
    assert marks.row()[roon.ACTION_FIRED_KEY] is None
    assert [i["title"] for i in marks.row()[roon.OFFERED_KEY]] == [
        "Queue", "Add Next", "Start Radio"]


def test_A_LEVEL_THAT_COULD_NOT_BE_READ_IS_A_timeout_AND_NOT_action_missing():
    """**THREE STATES WHERE THERE ARE THREE.** A level that could not be read
    is not a level without `Play Now`. The row tells them apart without
    reading any prose: an unread level leaves `offered` null under
    `browse_state: abandoned`, a read one puts the page there."""
    silent = GeneratedRoonApi(loads=[SEARCH_PAGE, TRACKS_LEVEL_1,
                                     TRACK_LEVEL_2, None, None])
    marks = roon.BrowseMarks()
    with pytest.raises(roon.BrowseTimeoutError) as caught:
        played_by_key(silent, marks)
    assert roon._refusal(caught.value)["reason"] == roon.REASON_TIMEOUT
    assert marks.row()[roon.OFFERED_KEY] is None
    assert marks.row()[roon.BROWSE_STATE_KEY] == roon.BROWSE_ABANDONED

    #: THE THIRD STATE, and the two controls, in the same arm: a page that
    #: WAS read and held no play, and a page that was read and played.
    missing = roon.BrowseMarks()
    with pytest.raises(roon.ActionMissingError):
        played_by_key(key_api(NOTHING_THAT_PLAYS), missing)
    assert missing.row()[roon.OFFERED_KEY] is not None
    assert missing.row()[roon.BROWSE_STATE_KEY] == roon.BROWSE_ANSWERED

    ok = roon.BrowseMarks()
    assert played_by_key(key_api(TRACK_ACTIONS), ok) is True
    assert ok.row()[roon.ACTION_FIRED_KEY] == "Play Now"


def test_THE_MARKS_ROW_CARRIES_THE_PAGE_THE_ERROR_STRING_IS_CUT_AT_200():
    """**THE THING TRUNCATED AND THE THING RECORDED ARE NOT ONE OBJECT.**

    `_refusal` runs the message through `sanitize_error`, which cuts at
    `base.ERROR_CHARS`. A level of nine actions is 284 characters of page and
    arrives in `error` as 199 ending in an ellipsis, with the last titles
    gone -- and an absence read off a cut page is not a reading, which is the
    mistake the 04:09Z amendment made about row 1187. The page rides
    `offered`, which nothing truncates, and the two are asserted against
    each other here so neither can quietly become the other.
    """
    long_page = _items(*[{"title": t, "item_key": f"a{n}", "hint": "action"}
                         for n, t in enumerate(
                             ("Queue", "Add Next", "Start Radio",
                              "Play From Here", "Add to Playlist",
                              "Add to Library", "Play Artist Radio",
                              "Tag as Favourite", "Export"))])
    marks = roon.BrowseMarks()
    with pytest.raises(roon.ActionMissingError) as caught:
        played_by_key(key_api(long_page), marks)

    refusal = {**roon._refusal(caught.value), **marks.row()}
    assert len(refusal["error"]) <= ERROR_CHARS
    assert refusal["error"].endswith("\u2026"), "the cut is the subject; see it happen"
    assert "Export" not in refusal["error"], "the tail of the page is gone"
    #: And it is all there on the row, in order, every title and hint.
    assert refusal[roon.OFFERED_KEY] == [
        {"title": t, "hint": "action"} for t in
        ("Queue", "Add Next", "Start Radio", "Play From Here",
         "Add to Playlist", "Add to Library", "Play Artist Radio",
         "Tag as Favourite", "Export")]


def test_roon_play_PUTS_THE_MARKS_ROW_ON_THE_KEY_WALK_AND_NOT_ON_THE_PATH():
    """Through the executor, where Ryan's robot meets it.

    The path branch is NOT threaded with marks, so it carries none rather
    than publishing `browse_calls: 0` for a walk nothing instrumented -- an
    absence printed as a measurement is the fault this whole surface keeps
    paying for.
    """
    def play(api, **args):
        a = adapter(api)
        if "key" in args:
            (found,) = a.search("Kitchen", "Ninajirachi", "track", 1)
            args = {**args, "key": found["key"]}
        return asyncio.run(tool_map(a)["roon_play"].executor(
            {"zone": "Kitchen", **args}, None))

    ok = play(key_api(ROW_1187_ARTIST_ACTIONS), key="x")
    assert ok["ok"] is True
    assert ok[roon.ACTION_FIRED_KEY] == "Shuffle"
    assert ok[roon.OFFERED_KEY][0]["title"] == "Shuffle"
    assert ok[roon.BROWSE_CALLS_KEY] > 0

    refused = play(key_api(NOTHING_THAT_PLAYS), key="x")
    assert refused["reason"] == roon.REASON_ACTION_MISSING
    assert len(refused[roon.OFFERED_KEY]) == 3

    by_path = play(GeneratedRoonApi(), path=["Library", "Artists", "Neil Young"])
    assert by_path["ok"] is True
    assert roon.BROWSE_CALLS_KEY not in by_path


# ------------------------------------------------- 293 step 2: filter, start


def _artists(n, start=0):
    return _items(*[{"title": f"Artist {i:04d}", "item_key": f"k{i}",
                     "hint": "list"} for i in range(start, start + n)])


def test_browse_path_FILTERS_BY_TITLE_AND_PAGES_AGAINST_THE_CORES_OWN_COUNT():
    """3,000 artists is not a page from the top (brief 293 step 2). The scan
    pages exactly as `_find_on_level` does -- the bound is the core's count,
    never a number chosen here -- and stops when `limit` rows have matched."""
    api = GeneratedRoonApi(
        script=[{"list": {"count": 250}}],
        loads=[_artists(100), _artists(100, 100), _artists(50, 200)])
    got = adapter(api).browse_path("Kitchen", [], 5, title_filter="t 021")
    assert [r["title"] for r in got["items"]] == ["Artist 0210", "Artist 0211",
                                                  "Artist 0212", "Artist 0213",
                                                  "Artist 0214"]
    assert got["filter"] == "t 021" and got["count"] == 250
    assert got["scanned"] == 216 and got["more"] is True


def test_start_SKIPS_AHEAD_AND_THE_ANSWER_SAYS_WHERE_IT_BEGAN():
    api = GeneratedRoonApi(script=[{"list": {"count": 250}}],
                           loads=[_artists(100, 100)])
    got = adapter(api).browse_path("Kitchen", [], 3, start=100)
    assert got["start"] == 100
    assert [r["title"] for r in got["items"]] == ["Artist 0100", "Artist 0101",
                                                  "Artist 0102"]
    offsets = [o["offset"] for n, o in api.calls if n == "browse_load"]
    assert offsets == [100]


def test_A_FILTER_THAT_RAN_OUT_OF_SCAN_SAYS_SO_RATHER_THAN_LOOKING_COMPLETE():
    """`shown` beside `count` was 287's split; `scanned` beside `more` is the
    same split for a filtered read. "3 matches" over a level of 3,000 reads
    as "that is all of them" unless the answer says how far it looked."""
    api = GeneratedRoonApi(script=[{"list": {"count": 100}}],
                           loads=[_artists(100)])
    got = adapter(api).browse_path("Kitchen", [], 2, title_filter="artist")
    assert got["shown"] == 2 and got["more"] is True and got["scanned"] == 3
    unfiltered = adapter(
        GeneratedRoonApi(script=[{"list": {"count": 3}}],
                         loads=[_artists(3)])).browse_path("Kitchen", [], 20)
    assert unfiltered["more"] is False and unfiltered["shown"] == 3


# --------------------------------------------------- the tools and the skill


def tool_map(adapter_obj):
    return {t.name: t for t in roon.build_transport(
        IntegrationStatus(name="roon"), "h:9330", adapter_obj)}


def test_THE_ONE_CALL_TOOL_IS_OFFERED_FIRST_AND_ITS_SCHEMA_IS_CLOSED():
    """The order of the list is the order the model reads it, and the churn
    290 measured came from a tool list whose first music verb was a search."""
    names = [t.name for t in roon.build_transport(
        IntegrationStatus(name="roon"), "h:9330", None)]
    assert names[0] == "roon_play_music"
    spec = tool_map(None)["roon_play_music"].parameters
    assert spec["additionalProperties"] is False
    assert spec["required"] == ["zone", "query", "type"]
    assert spec["properties"]["action"]["enum"] == list(
        roon.ACTION_TITLES_OBSERVED)
    assert tool_map(None)["roon_play_music"].read_only is False


@pytest.mark.parametrize("exc,slug", [
    (roon.ActionMissingError("x"), roon.REASON_ACTION_MISSING),
    (roon.PlayUnconfirmedError("x"), roon.REASON_PLAY_UNCONFIRMED),
])
def test_THE_TWO_NEW_REFUSALS_GET_THEIR_OWN_DECLARED_SLUG(exc, slug):
    """Both subclass `LookupError` like the other four, so the ladder's order
    is the whole correctness of `_refusal` -- an `isinstance` against the
    base would swallow all six."""
    assert roon._refusal(exc)["reason"] == slug
    assert slug in roon.REFUSAL_REASONS


def test_EVERY_REFUSAL_THE_ONE_CALL_TOOL_CAN_GIVE_CARRIES_A_DECLARED_SLUG():
    """Through the executor, which is where Ryan's robot meets it, and with
    the retry census riding on each one (287)."""
    def run(api, **args):
        a = adapter(api)
        return asyncio.run(tool_map(a)["roon_play_music"].executor(
            {"zone": "Kitchen", "query": "Ninajirachi", "type": "track",
             **args}, None))

    bad = run(track_api(), type="symphony")
    assert bad["reason"] == roon.REASON_BAD_TYPE

    ok = run(track_api())
    assert ok["ok"] is True and ok["title"] == "London Song"
    assert ok[roon.BROWSE_STATE_KEY] == roon.BROWSE_ANSWERED

    album = run(album_api(), type="album")
    assert album["ok"] is False
    assert album["reason"] == roon.REASON_ACTION_MISSING
    assert album[roon.BROWSE_RETRIED_KEY] is False

    silent = run(GeneratedRoonApi(script=[None, None]))
    assert silent["reason"] == roon.REASON_TIMEOUT

    empty = run(GeneratedRoonApi(loads=[_items(
        {"title": "No Results", "item_key": "nr"})]))
    assert empty["reason"] == roon.REASON_NO_RESULTS

    for answer in (bad, ok, album, silent, empty):
        assert answer["reason" if not answer.get("ok") else "ok"] is not None
        assert roon.BROWSE_CALLS_KEY in answer


def test_THE_PROMPTS_MUSIC_PROCEDURE_AGREES_WITH_THE_CODE():
    """**ONE OWNER FOR A SET TWO FILES AGREE ON.** Brief 293 step 3 asks for
    his zone names "read from the tool's own `roon_zones` answer, not typed",
    and the reading is results 290 section 1.6 -- row 1028's answer from his
    core. It lives in `roon.ZONES_OBSERVED` and the prompt quotes it; this
    arm is what stops the prompt drifting into a second, older list.
    """
    body = (pathlib.Path(__file__).resolve().parents[2]
            / "prompts" / "TOOLS.md").read_text()
    assert "#### Music" in body
    for zone in roon.ZONES_OBSERVED:
        assert f"`{zone}`" in body, zone
    for name in ("roon_play_music", "roon_search", "roon_browse",
                 "roon_play", "roon_zones", "roon_volume", "roon_now_playing"):
        assert name in body, name
    #: Every refusal slug the model can be handed is explained in the text,
    #: because a slug the procedure does not name is one it will paraphrase.
    for slug in (roon.REASON_NO_RESULTS, roon.REASON_TIMEOUT,
                 roon.REASON_ACTION_MISSING, roon.REASON_PLAY_UNCONFIRMED):
        assert f"`{slug}`" in body, slug
    #: And no volume default is written in, because none was ever measured.
    assert roon.VOLUME_DEFAULTS_OBSERVED == {}
    #: BRIEF 617: and no ceiling is written in either: `ROON_VOLUME_CAP` can
    #: move it, and the tool's own description states the resolved one.
    assert "from 0 to the\nceiling its own description gives" in body
    assert f"0 to {roon.VOLUME_CAP_DEFAULT}" not in body


# ===========================================================================
# 293'S ALBUM LEG (the correction of 2026-10-29 04:28Z): the one-call walk
# makes `play_key`'s descent, records what it was offered, and an artist
# plays by `Shuffle`.
# ===========================================================================

#: **ROW 1188'S SHAPE, AS gx10-1 MEASURED IT** (results 293's 11.4a part,
#: Ryan's `Neil Young` ask): the artist's own page answered `Play Artist`
#: with hint `action_list` at index 0 and **19 siblings hint `list`**, 20 by
#: the core's own `list.count` (row 1189, `count_from "core"`). The SHAPE is
#: the measurement -- one `action_list` among `list` siblings, 20 rows -- and
#: the siblings' titles are NOT the core's: the record names `Play Artist`
#: and the count, not the other nineteen, so they are written here as what
#: they are rather than invented into a reading of his library.
ROW_1188_ARTIST_PAGE = _items(
    {"title": "Play Artist", "item_key": "pa", "hint": "action_list"},
    *[{"title": f"(sibling {n:02d}, title unrecorded)", "item_key": f"s{n}",
       "hint": "list"} for n in range(1, 20)])

#: A level that names TWO action lists. Not a reading of anything: it is the
#: case the rule below must refuse, because the hint stops identifying one
#: item the moment there are two of them and taking either is a position.
TWO_ACTION_LISTS = _items(
    {"title": "Play Artist", "item_key": "pa", "hint": "action_list"},
    {"title": "Play Artist Radio", "item_key": "par", "hint": "action_list"},
    {"title": "Albums", "item_key": "alb", "hint": "list"})

#: An album's level 3 **IS STILL ABSENT FROM THE RECORD** -- 290 section 2.10
#: asked for it, 290 step 4's probe was written and run and stopped at the
#: extension approval (results 290 section 5.7), so on 2026-10-29 nobody has
#: read it. This is row 1188's measured shape wearing an album's titles, and
#: it is here to drive the MECHANISM, not to claim a page: what is known
#: about an album is that row 1190 played `Harvest` through `play_key`, whose
#: walk enters an `action_list` without counting the level, so an album's
#: action level exists and is reachable by this descent.
ALBUM_LEVEL_3_SHAPED_LIKE_1188 = _items(
    {"title": "Play Album", "item_key": "pal", "hint": "action_list"},
    {"title": "London Song", "item_key": "t1", "hint": "list"},
    {"title": "Delete", "item_key": "t2", "hint": "list"})


def played_in_one_call(api, kind="track", action=None, marks=None,
                       query="Ninajirachi", shuffle=False):
    a = adapter(api)
    args = () if action is None else (action,)
    return a.play_music("Kitchen", query, kind, *args, marks=marks,
                        shuffle=shuffle)


def test_AN_action_list_THE_CORE_NAMED_IS_ENTERED_EVEN_WITH_SIBLINGS():
    """**ROW 1188'S REFUSAL SITE, AND IT IS NOT A CHOICE** (results 293's
    11.4a part, item 2).

    `walk_to_actions` descended a level of exactly ONE item, so Ryan's
    `Neil Young` page -- `Play Artist`, hint `action_list`, with 19 `list`
    siblings -- refused `action_missing` with the action list it wanted
    sitting at index 0 of the page it was refusing. The core NAMED that
    level an action list; entering it is a read, there is nothing to pick,
    and `roon_play_music(type="artist")` could not play anything at all
    while this refused.

    BRIEF 658: an artist's DEFAULT play now goes to an album, so this walk
    is the one radio (and shuffle) take -- driven here by `Start Radio`.
    """
    api = GeneratedRoonApi(loads=[SEARCH_PAGE, _items(
        {"title": "Neil Young", "item_key": "ar1", "hint": "list"}),
        ROW_1188_ARTIST_PAGE, TRACK_ACTIONS])
    marks = roon.BrowseMarks()
    got = played_in_one_call(api, "artist", action="Start Radio", marks=marks,
                             query="Neil Young")

    assert got["action"] == "Start Radio" and got["title"] == "Neil Young"
    #: It entered the action list the core named, and then fired by title.
    assert browsed_keys(api) == [None, "cat-artist", "ar1", "pa", "a-radio"]
    #: And the level that played is on the row, which is the half of this
    #: leg that makes the next album ask a measurement.
    assert [i["title"] for i in marks.row()[roon.OFFERED_KEY]] == [
        "Play Now", "Add Next", "Queue", "Start Radio"]
    assert marks.row()[roon.ACTION_FIRED_KEY] == "Start Radio"


def test_TWO_ACTION_LISTS_ON_ONE_LEVEL_ARE_AN_AMBIGUITY_AND_REFUSE():
    """The hint identifies ONE item or it identifies nothing.

    Two action lists and the walk is back to picking by position, which is
    the fault this whole leg removes. It refuses with the page attached and
    browses neither, and the three-different-titles case (`TRACKS_LEVEL_1`
    under an album, 43 of 43 hint `action_list`) refuses for the same reason.
    """
    api = GeneratedRoonApi(loads=[SEARCH_PAGE, _items(
        {"title": "Neil Young", "item_key": "ar1", "hint": "list"}),
        TWO_ACTION_LISTS, TRACK_ACTIONS])
    marks = roon.BrowseMarks()
    with pytest.raises(roon.ActionMissingError) as caught:
        played_in_one_call(api, "artist", action="Start Radio", marks=marks,
                           query="Neil Young")
    assert browsed_keys(api) == [None, "cat-artist", "ar1"], "neither entered"
    assert "'Play Artist' (hint 'action_list')" in str(caught.value)
    assert [i["title"] for i in marks.row()[roon.OFFERED_KEY]] == [
        "Play Artist", "Play Artist Radio", "Albums"]


def test_THE_ALBUM_WALK_IS_play_keyS_DESCENT_AND_THE_LEVEL_LANDS_ON_THE_ROW():
    """**THE ALBUM LEG** (293's correction of 04:28Z, part 1).

    An album's action level has never been read: 290 section 2.10 asked for
    it and 290 step 4's probe stopped at the extension approval (290 section
    5.7). What IS known is row 1190 -- `Harvest` played through `play_key`,
    whose walk enters an `action_list` without counting the level -- so the
    level exists and that descent reaches it. This drives the one-call path
    down the same descent: the album's repeat (measured, hint `list`), then
    the `action_list` the core names on the level below it, then the action
    BY TITLE. The fixture's titles are not a reading of a core; the shape is
    row 1188's, which is.

    **AND `offered` RIDES THE PLAY, NOT ONLY THE REFUSAL**, which is the
    other half of the correction: row 1190 played an album and recorded
    neither what it fired nor what the level held, which is the only reason
    an album's action titles are still unrecorded. The first live album ask
    now writes them whether it starts or not.
    """
    api = GeneratedRoonApi(
        script=[{"list": {"count": 6}}, {"list": {"count": 43}},
                {"list": {"count": 1}}, {"list": {"count": 3}},
                {"list": {"count": 4}}, {"list": {"count": 1}}],
        loads=[SEARCH_PAGE, ALBUMS_LEVEL_1, ALBUM_LEVEL_2,
               ALBUM_LEVEL_3_SHAPED_LIKE_1188, TRACK_ACTIONS])
    marks = roon.BrowseMarks()
    got = played_in_one_call(api, "album", marks=marks)

    assert got["title"] == "I Love My Computer"
    assert got["action"] == "Play Now"
    assert got["action_state"] == roon.ACTION_CONFIRMED
    #: The descent: the album, its repeat, the action list, then the action.
    assert browsed_keys(api) == [None, "cat-album", "al1", "al1r", "pal",
                                 "a-now"]
    row = marks.row()
    assert [i["title"] for i in row[roon.OFFERED_KEY]] == [
        "Play Now", "Add Next", "Queue", "Start Radio"]
    #: The core's own count for the level the titles came from, so a bounded
    #: page cannot be read as a whole one (results 293's 11.5 part).
    assert row[roon.OFFERED_COUNT_KEY] == 4
    assert row[roon.ACTION_FIRED_KEY] == "Play Now"


def test_AN_ARTIST_PLAYS_BY_Shuffle_IN_ONE_CALL_AND_THE_ANSWER_SAYS_SO():
    """**ROW 1187'S PAGE, THROUGH THE ONE-CALL PATH** (293's correction of
    04:28Z, part 2).

    His own turn r2807ffffddba asked for an artist and the page answered
    `Shuffle` and `Start Radio` and no `Play Now` -- a real absence, the
    whole refusal 129 characters against a 200-character cut. The planning
    session ruled that `Shuffle` IS what playing an artist means, so the
    default action takes `PLAY_ACTION_PREFERENCE` by title rather than one
    title and nothing else, and the ANSWER carries the words for it: "it
    kept offering me shuffle instead of just playing it" was the robot
    reading its own refusal, and a reply that calls a shuffle "playing" is
    the same fault with the sign flipped.

    Since briefs 658 and 856 (decision 258) this page is reached as a SHUFFLE
    only when his words asked for one (`shuffle`); unasked, an artist plays
    an album or is refused `no_album` (test_856).
    """
    api = GeneratedRoonApi(loads=[SEARCH_PAGE, _items(
        {"title": "Neil Young", "item_key": "ar1", "hint": "action_list"}),
        _items({"title": "Neil Young", "item_key": "ar1r",
                "hint": "action_list"}), ROW_1187_ARTIST_ACTIONS])
    marks = roon.BrowseMarks()
    got = played_in_one_call(api, "artist", marks=marks, query="Neil Young",
                             shuffle=True)

    assert got["action"] == "Shuffle"
    assert got[roon.SAY_KEY] == "shuffling Neil Young"
    assert browsed_keys(api)[-1] == "a-shuffle"
    assert marks.row()[roon.ACTION_FIRED_KEY] == "Shuffle"
    assert [i["title"] for i in marks.row()[roon.OFFERED_KEY]] == [
        "Shuffle", "Start Radio"]
    #: The control, and it is the same call with a different page: where the
    #: core DOES offer `Play Now`, the preference takes it and the words are
    #: the other ones. `Shuffle` is a fallback, not a new default.
    assert played_in_one_call(track_api())[roon.SAY_KEY] == (
        "playing London Song")


def test_Start_Radio_AND_Queue_ARE_NEVER_CHOSEN_UNASKED_IN_ONE_CALL():
    """The one-call default is `Play Now` and nothing else (brief 658: not
    `Shuffle` either, unless he asked): each other title answers a different
    question from the one he asked, and reaching for the next plausible
    title is the guess a positional pick was making silently. The refusal
    names what it was looking for and fires nothing."""
    api = GeneratedRoonApi(loads=[SEARCH_PAGE, TRACKS_LEVEL_1, TRACK_LEVEL_2,
                                  NOTHING_THAT_PLAYS])
    marks = roon.BrowseMarks()
    with pytest.raises(roon.ActionMissingError) as caught:
        played_in_one_call(api, marks=marks)
    assert "no 'Play Now' for" in str(caught.value)
    assert "Shuffle" not in str(caught.value)
    assert browsed_keys(api)[-1] == "t1r", "nothing was fired"
    assert marks.row()[roon.ACTION_FIRED_KEY] is None
    assert [i["title"] for i in marks.row()[roon.OFFERED_KEY]] == [
        "Queue", "Add Next", "Start Radio"]
    #: And asked for BY NAME it fires, because then it is his verb and not
    #: the tool's guess.
    radio = GeneratedRoonApi(loads=[SEARCH_PAGE, TRACKS_LEVEL_1,
                                    TRACK_LEVEL_2, NOTHING_THAT_PLAYS])
    got = played_in_one_call(radio, action="Start Radio")
    assert got["action"] == "Start Radio"
    assert got[roon.SAY_KEY] == "starting radio for London Song"
    assert browsed_keys(radio)[-1] == "a-radio"


def test_A_VERB_HE_NAMED_IS_MATCHED_EXACTLY_AND_NEVER_SUBSTITUTED():
    """**THE FALLBACK IS SCOPED TO THE DEFAULT**, which is the whole reason
    it is safe. "Play Now" is the tool's word for "play it" and the page
    decides which title that is; `Queue` is a word HE said, and answering a
    queue request with a shuffle would be the 04:09Z amendment's phantom
    made real. A page with no `Queue` refuses even though it offers two
    things that play."""
    api = GeneratedRoonApi(loads=[SEARCH_PAGE, _items(
        {"title": "Neil Young", "item_key": "ar1", "hint": "action_list"}),
        _items({"title": "Neil Young", "item_key": "ar1r",
                "hint": "action_list"}), ROW_1187_ARTIST_ACTIONS])
    with pytest.raises(roon.ActionMissingError) as caught:
        played_in_one_call(api, "artist", action="Queue", query="Neil Young")
    assert "no 'Queue' for" in str(caught.value)
    assert "Shuffle" not in str(caught.value).split(":")[0]
    assert browsed_keys(api)[-1] == "ar1r", "nothing was fired"


def test_THE_WORDS_FOR_AN_ACTION_ARE_DATA_AND_AN_UNKNOWN_TITLE_IS_QUOTED():
    """`say_action` over every title this repository has READ, and the one
    thing it must not do: invent a verb for a title nobody has measured. A
    core offering `Play From Here` gets its own words back."""
    assert roon.say_action("Play Now", "Harvest") == "playing Harvest"
    assert roon.say_action("Shuffle", "Neil Young") == "shuffling Neil Young"
    assert roon.say_action("queue", "Harvest") == "queued Harvest"
    assert roon.say_action("Play From Here", "Harvest") == (
        "Play From Here: Harvest")
    #: Every title the preference can fire has words, or the reply falls back
    #: to a slug the moment the fallback does its job.
    for title in roon.PLAY_ACTION_PREFERENCE:
        assert title in roon.ACTION_SAID


def test_THE_ONE_CALL_ANSWER_CARRIES_THE_ACTION_AND_ITS_WORDS_THROUGH_THE_TOOL():
    """Through the executor, where Ryan's robot meets it: the artist page
    plays, the answer says `Shuffle` and "shuffling", and the level it chose
    from rides the row the 200-character `error` cut does not reach."""
    api = GeneratedRoonApi(loads=[SEARCH_PAGE, _items(
        {"title": "Neil Young", "item_key": "ar1", "hint": "action_list"}),
        _items({"title": "Neil Young", "item_key": "ar1r",
                "hint": "action_list"}), ROW_1187_ARTIST_ACTIONS])
    got = asyncio.run(tool_map(adapter(api))["roon_play_music"].executor(
        {"zone": "Kitchen", "query": "Neil Young", "type": "artist",
         "shuffle": True}, None))
    assert got["ok"] is True and got["action"] == "Shuffle"
    assert got[roon.SAY_KEY] == "shuffling Neil Young"
    assert got[roon.ACTION_FIRED_KEY] == "Shuffle"
    assert [i["title"] for i in got[roon.OFFERED_KEY]] == ["Shuffle",
                                                           "Start Radio"]


def test_THE_PROMPT_TELLS_HIM_WHICH_ACTION_FIRED_AND_THE_CODE_AGREES():
    """One owner for a set two files agree on, 293's album leg: the words
    the prompt asks the model to use are the words the tool computes."""
    body = (pathlib.Path(__file__).resolve().parents[2]
            / "prompts" / "TOOLS.md").read_text()
    assert f"`{roon.SAY_KEY}`" in body
    assert roon.say_action(roon.ACTION_SHUFFLE, "Neil Young") in body
    #: BRIEF 658: and the album's words, as `_play_artist_album` builds them.
    assert (roon.say_action(roon.ACTION_PLAY_NOW, "Harvest") + " by Neil Young"
            in body)
