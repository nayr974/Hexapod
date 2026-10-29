"""`RoonAdapter` driven against a fake GENERATED FROM THE INSTALLED `RoonApi`.

**WHY THIS FILE EXISTS, AND IT IS NOT A SECOND COPY OF
`test_roon_transport.py`.** That file fakes `RoonAdapter` -- OUR class -- so it
drives the six tools and the refusal shapes and never once asks whether the
adapter's calls into `roonapi` are calls that exist. On 2026-10-18 they were
not: `RoonAdapter.search` called `api.search_media(...)`, which `roonapi` 0.1.6
does not define, so **every** search raised `AttributeError` and was reported as
a polite refusal; and `play` handed `play_media` the list `[kind, query]` where
that method's own docstring says it wants a browse path from the root. Six tools
were offered to Ryan, two of them could never work, and the whole suite was
green -- because the stub was one level too high. That is CLAUDE.md's
hand-written-stub rule (2026-09-27, one field added to `Match` and seven files'
stand-ins) and its reader-fixture rule (2026-09-26, "a reader's test fixture is
BUILT BY CALLING THE WRITER") arriving together.

So the fake here is **generated**: its attribute surface is taken from
`inspect.getmembers(RoonApi)` at import, and asking it for a name the installed
class does not have raises `AttributeError` the same way the real one does.
**A method that does not exist cannot be called green in this file.** It is the
same discipline as building a fixture by calling the writer, pointed at a
third-party library instead of at our own store.

The fake answers from a SCRIPT and records every call, so the arms assert the
CALL SHAPE -- the hierarchy, the zone id, the item keys, the order. There is no
Roon core reachable from gx10-2, so the shape is all this box can certify;
whether Roon's search hierarchy answers with the headings the API documents is
owed from one bench query on gx10-1 and is marked owed in results 221.
"""

from __future__ import annotations

import inspect

import pytest
from brain.integrations import roon
from roonapi import RoonApi

REAL = {n for n, _ in inspect.getmembers(RoonApi) if not n.startswith("_")}

#: ==========================================================================
#: 286: THE DOUBLE IS A SECOND SPELLER, AND THIS ONE AGREED WITH THE CODE
#: AGAINST THE CORE.
#: ==========================================================================
#:
#: `search` sent `"search_input": query` and the arm below asserted
#: `first["search_input"] == "harvest"`, so the suite certified the
#: misspelling instead of catching it, and every music search Ryan made for
#: eight days searched for the empty string. The double accepted the key
#: because it accepted ANY key: `self.calls.append(("browse_browse",
#: dict(opts)))` records a request without ever asking whether it is one Roon
#: would understand. A double that accepts anything cannot refute anything.
#:
#: **THE SOURCE.** `roonapi` 0.1.6 is a pass-through here -- `browse_browse`
#: is `return self._request(SERVICE_BROWSE + "/browse", opts)` and the string
#: `input` does not appear anywhere in the installed package's six modules --
#: so the field set is not the library's to document and the library names its
#: reference in that method's own docstring:
#: https://github.com/RoonLabs/node-roon-api-browse/blob/master/lib.js
#: (read 2026-10-26, 9,944 bytes, sha256
#: d2d73296ae019eb35c1edf100291f97f9d0f7f478d2d6ae04f6fa09bebd06c64). The
#: `@param` lines of `RoonApiBrowse.prototype.browse` are these nine and no
#: others; `input` is "Input from the input box"; `count` belongs to
#: `prototype.load` ("Number of items to load. Defaults to 100.") and is NOT a
#: browse field, which is why 286 dropped it from the search request rather
#: than writing an exception into this set. An exception here is how the next
#: `search_input` gets in.
BROWSE_REQUEST_FIELDS = frozenset({
    "hierarchy", "multi_session_key", "item_key", "input",
    "zone_or_output_id", "pop_all", "pop_levels", "refresh_list",
    "set_display_offset"})

#: The `opts.hierarchy` values the same comment block lists.
BROWSE_HIERARCHIES = frozenset({
    "browse", "playlists", "settings", "internet_radio", "albums", "artists",
    "genres", "composers", "search"})


class UndocumentedBrowseRequest(AssertionError):
    """A browse request Roon's own API description does not describe."""


def check_browse_request(opts):
    """Refuse a browse request Roon would not understand. 286 step 2.

    Its own module-level function so an arm can drive it with a bad request
    directly: an instrument is seen to fail before it is trusted, and the
    instrument here is the refusal, not the adapter.
    """
    unknown = sorted(set(opts) - BROWSE_REQUEST_FIELDS)
    if unknown:
        raise UndocumentedBrowseRequest(
            f"browse opts carry {unknown} -- not fields of Roon's browse "
            f"request; it documents {sorted(BROWSE_REQUEST_FIELDS)}. A core "
            f"IGNORES an unknown field, so this is a silent wrong answer in "
            f"production (286: `search_input` searched for nothing)")
    if "hierarchy" not in opts:
        raise UndocumentedBrowseRequest("browse opts carry no `hierarchy`")
    if opts["hierarchy"] not in BROWSE_HIERARCHIES:
        raise UndocumentedBrowseRequest(
            f"hierarchy {opts['hierarchy']!r} is not one Roon documents")
    #: lib.js, verbatim: "It is not valid to provide `pop_all` and `item_key`
    #: at the same time".
    if opts.get("pop_all") and "item_key" in opts:
        raise UndocumentedBrowseRequest(
            "`pop_all` and `item_key` in one browse request")


class GeneratedRoonApi:
    """Only what the installed `RoonApi` has, answering from a script."""

    def __init__(self, *, zones=None, script=None, loads=None) -> None:
        self.zones = zones if zones is not None else {
            "z1": {"display_name": "Kitchen", "state": "playing",
                   "outputs": [{"output_id": "o1"}]}}
        self._script = list(script or [])
        self._loads = list(loads or [])
        self.calls: list[tuple[str, object]] = []

    def __getattr__(self, name):
        #: THE WHOLE POINT. `__getattr__` runs only for names not found
        #: normally, so anything defined below is reached directly and
        #: everything else lands here -- where a name the INSTALLED class does
        #: not carry raises exactly as the real object would.
        if name not in REAL:
            raise AttributeError(
                f"{name!r} is not on the installed RoonApi "
                f"(roonapi 0.1.6 has {len(REAL)} public members)")
        raise AssertionError(
            f"{name!r} exists on RoonApi but this fake scripts no answer for it; "
            f"add one rather than letting the arm pass on a mock's default")

    # -- the three the adapter is allowed to use, each recorded ---------------

    def browse_browse(self, opts):
        #: **BEFORE THE CALL IS RECORDED, NOT AFTER.** A refused request must
        #: not reach `calls`, or an arm counting browses would count one the
        #: core would have thrown away.
        check_browse_request(dict(opts))
        self.calls.append(("browse_browse", dict(opts)))
        return self._script.pop(0) if self._script else {"list": {"count": 1}}

    def browse_load(self, opts):
        self.calls.append(("browse_load", dict(opts)))
        return self._loads.pop(0) if self._loads else {"items": []}

    def play_media(self, zone_or_output_id, path, action=None, report_error=True):
        self.calls.append(("play_media", (zone_or_output_id, list(path), action)))
        return True

    def browsed(self):
        return [o for n, o in self.calls if n == "browse_browse"]


def adapter(api):
    return roon.RoonAdapter("h", 9330, "t", api=api)


def _items(*rows):
    return {"items": list(rows)}


CATEGORIES = _items({"title": "Artists", "item_key": "cat-artist"},
                    {"title": "Albums", "item_key": "cat-album"},
                    {"title": "Tracks", "item_key": "cat-track"})


# --------------------------------------------------------------- the surface


def test_THE_FAKE_REFUSES_A_NAME_THE_INSTALLED_LIBRARY_DOES_NOT_HAVE():
    """The generator itself is driven before anything is built on it.

    An instrument is seen to fail before it is trusted; a fake that silently
    answered every name would make this whole file a decoration.
    """
    api = GeneratedRoonApi()
    with pytest.raises(AttributeError):
        api.search_media  # noqa: B018 - the attribute access IS the subject
    assert "browse_browse" in REAL and "play_id" in REAL


def test_search_media_IS_NOT_ON_THE_INSTALLED_LIBRARY_AT_ALL():
    """**THE PRE-221 DEFECT, PINNED AS A FACT ABOUT THE DEPENDENCY.**

    If a future `roonapi` adds `search_media`, this goes red and somebody reads
    this file and decides deliberately -- which is the opposite of how the call
    got here.
    """
    assert "search_media" not in REAL, (
        "roonapi now has search_media; 221 routed around its absence and the "
        "choice should be re-read, not silently kept")
    assert not hasattr(roon.RoonAdapter, "_first_zone_id"), (
        "_first_zone_id is a positional pick out of a listing and 221 removed it")


def test_THE_DOUBLE_REFUSES_THE_FIELD_THAT_SURVIVED_EIGHT_DAYS_OF_GREEN():
    """**286, AND THE REFUSAL IS DRIVEN BEFORE ANYTHING IS BUILT ON IT.**

    The request the adapter sent until 2026-10-26, handed straight to the
    check. If this passes silently the rest of this file is decoration again:
    a double that accepts any key is exactly how `search_input` reached
    production and stayed there under nineteen green arms.
    """
    sent_until_286 = {"hierarchy": "search", "zone_or_output_id": "z1",
                      "multi_session_key": "z1", "search_input": "harvest",
                      "pop_all": True, "count": 100}
    with pytest.raises(UndocumentedBrowseRequest) as caught:
        check_browse_request(sent_until_286)
    #: BOTH undocumented keys named, so the message is the correction.
    assert "'count'" in str(caught.value) and "'search_input'" in str(caught.value)

    #: And the same request with the one field corrected still fails on
    #: `count`, which is a `load` field: the set has no exception in it.
    with pytest.raises(UndocumentedBrowseRequest):
        check_browse_request({**{k: v for k, v in sent_until_286.items()
                                 if k != "search_input"}, "input": "harvest"})

    #: The positive control: what the adapter sends now.
    check_browse_request({"hierarchy": "search", "zone_or_output_id": "z1",
                          "multi_session_key": "z1", "input": "harvest",
                          "pop_all": True})


def test_THE_DOUBLE_REFUSES_THE_TWO_OTHER_THINGS_lib_js_DECLARES_INVALID():
    """A missing or unknown `hierarchy`, and lib.js's one stated conflict:
    "It is not valid to provide `pop_all` and `item_key` at the same time"."""
    with pytest.raises(UndocumentedBrowseRequest):
        check_browse_request({"input": "x"})
    with pytest.raises(UndocumentedBrowseRequest):
        check_browse_request({"hierarchy": "libary"})
    with pytest.raises(UndocumentedBrowseRequest):
        check_browse_request({"hierarchy": "search", "pop_all": True,
                              "item_key": "k1"})


def test_EVERY_BROWSE_THE_ADAPTER_MAKES_PASSES_THE_DOUBLES_CHECK():
    """The check is not an unreached branch: a whole search-and-play walk is
    driven through it and every request it issues is one Roon documents."""
    api = GeneratedRoonApi(loads=[
        CATEGORIES,
        _items({"title": "Harvest", "item_key": "k1"}),
        _items({"title": "Play Now", "hint": "action", "item_key": "now"})])
    a = adapter(api)
    (found,) = a.search("Kitchen", "harvest", "album", 1)
    assert a.play_key("Kitchen", found["key"]) is True
    browsed = api.browsed()
    #: The search, the category entered, the item, the action: four, and the
    #: count is asserted so a walk that stopped early cannot pass this arm by
    #: checking nothing.
    assert len(browsed) == 4
    for opts in browsed:
        assert set(opts) <= BROWSE_REQUEST_FIELDS, sorted(set(opts))


# ----------------------------------------------------------------- searching


def test_SEARCH_BROWSES_THE_NAMED_ZONE_AND_RETURNS_KEYS_THAT_NAME_THEIR_HIERARCHY():
    api = GeneratedRoonApi(loads=[
        CATEGORIES,
        _items({"title": "Harvest", "subtitle": "Neil Young", "item_key": "k1"},
               {"title": "Harvest Moon", "subtitle": "Neil Young", "item_key": "k2"})])
    got = adapter(api).search("Kitchen", "harvest", "album", 5)
    #: THE KEY NAMES ITS HIERARCHY **AND ITS SEARCH**. The generation is what
    #: makes a stale key refusable instead of playable; see the stale-key arm.
    assert got == [
        {"key": "search:1:k1", "title": "Harvest", "subtitle": "Neil Young"},
        {"key": "search:1:k2", "title": "Harvest Moon", "subtitle": "Neil Young"}]

    first, second = api.browsed()
    #: THE SEARCH IS THE CORE'S OWN, in the search hierarchy, with `pop_all` so
    #: it starts from the top rather than wherever the last call left the
    #: session -- a browse session is stateful and an unreset one is the
    #: cross-call contamination this adapter would otherwise carry.
    assert first["hierarchy"] == "search" and first["pop_all"] is True
    #: **THE FIELD THE LIBRARY'S OWN REFERENCE SPELLS** (286). This line read
    #: `first["search_input"] == "harvest"` until 2026-10-26 and was green for
    #: eight days over a request that searched for nothing.
    assert first["input"] == "harvest"
    assert "search_input" not in first, (
        "the query went back into a field Roon's browse request does not have")
    #: THE ZONE, RESOLVED BY NAME, on every call. Not the first in the listing.
    assert first["zone_or_output_id"] == "z1"
    #: AND THE SECOND BROWSE ENTERS THE CATEGORY FOR THE KIND ASKED FOR.
    assert second["item_key"] == "cat-album"


def test_THE_LIMIT_IS_THE_CALLERS_AND_IS_NOT_EXCEEDED():
    api = GeneratedRoonApi(loads=[
        CATEGORIES,
        _items(*[{"title": f"t{i}", "item_key": f"k{i}"} for i in range(9)])])
    got = adapter(api).search("Kitchen", "q", "track", 3)
    assert [r["title"] for r in got] == ["t0", "t1", "t2"]


def test_AN_ITEM_WITH_NO_KEY_IS_DROPPED_RATHER_THAN_OFFERED_UNPLAYABLE():
    """A row the model can see and cannot play is worse than one it never saw:
    it would call `roon_play` with an empty key and read the refusal as the
    core's."""
    api = GeneratedRoonApi(loads=[
        CATEGORIES,
        _items({"title": "a heading", "subtitle": ""},
               {"title": "playable", "item_key": "k9"})])
    assert adapter(api).search("Kitchen", "q", "track", 5) == [
        {"key": "search:1:k9", "title": "playable", "subtitle": ""}]


def test_A_MISSING_CATEGORY_NAMES_WHAT_THE_CORE_DID_OFFER():
    """**THE DENOMINATOR, because this box cannot read the core's own words.**

    The category headings are Roon's, not ours, and gx10-2 has no core to check
    them against. An empty list would read identically to "no matches" and the
    mistake would be unfalsifiable afterwards; naming what the core offered
    makes the FIRST live call diagnostic. **286 changed which refusal this
    lands on** -- `Albums` is now an observed title, so an absence is
    `NoResultsError` -- and NOT what it carries, which is the point of the arm.
    """
    api = GeneratedRoonApi(loads=[_items({"title": "Composers", "item_key": "c"})])
    with pytest.raises(LookupError) as exc:
        adapter(api).search("Kitchen", "q", "album", 5)
    assert "Albums" in str(exc.value) and "Composers" in str(exc.value)


def test_AN_UNKNOWN_ZONE_RAISES_BEFORE_ANY_BROWSE():
    api = GeneratedRoonApi()
    with pytest.raises(LookupError):
        adapter(api).search("Nowhere", "q", "album", 5)
    assert api.calls == [], "it browsed before resolving the zone"


# ------------------------------------------------------------------- playing


def test_PLAY_WALKS_THE_ACTION_IN_THE_HIERARCHY_THE_KEY_CAME_FROM():
    """**AND NOT THROUGH `play_id`, WHICH HARDCODES `hierarchy: browse`.**

    An `item_key` is scoped to the hierarchy and session that issued it, so a
    search key replayed under `browse` is a cross-hierarchy key: it may resolve,
    and when it does not it fails exactly like a stale key.
    """
    api = GeneratedRoonApi(loads=[
        CATEGORIES,
        _items({"title": "Harvest", "item_key": "k1"}),
        _items({"title": "Play Album", "hint": "action_list", "item_key": "al"}),
        _items({"title": "Play Now", "hint": "action", "item_key": "now"})])
    a = adapter(api)
    (found,) = a.search("Kitchen", "harvest", "album", 1)
    assert a.play_key("Kitchen", found["key"]) is True
    keys = [(o["hierarchy"], o.get("item_key")) for o in api.browsed()][2:]
    assert keys == [("search", "k1"), ("search", "al"), ("search", "now")]
    assert all(o["zone_or_output_id"] == "z1" for o in api.browsed())
    assert not any(n == "play_media" for n, _ in api.calls)


def test_AN_ACTION_WITHOUT_AN_ACTION_LIST_IS_PLAYED_IN_ONE_STEP():
    api = GeneratedRoonApi(loads=[
        CATEGORIES,
        _items({"title": "Harvest", "item_key": "k1"}),
        _items({"title": "Play Now", "hint": "action", "item_key": "now"})])
    a = adapter(api)
    (found,) = a.search("Kitchen", "harvest", "album", 1)
    assert a.play_key("Kitchen", found["key"]) is True
    assert [o.get("item_key") for o in api.browsed()][2:] == ["k1", "now"]


def test_A_LIST_IS_REFUSED_RATHER_THAN_BROWSED_INTO():
    """Browsing a list navigates; it does not play. A `True` here would be the
    tool answering "done" to something that never started."""
    api = GeneratedRoonApi(loads=[
        CATEGORIES,
        _items({"title": "Harvest", "item_key": "k1"}),
        _items({"title": "Tracks", "hint": "list", "item_key": "l1"})])
    a = adapter(api)
    (found,) = a.search("Kitchen", "harvest", "album", 1)
    with pytest.raises(LookupError) as exc:
        a.play_key("Kitchen", found["key"])
    assert "not playable" in str(exc.value) and "list" in str(exc.value)


@pytest.mark.parametrize("key", ["k1", "", "nope:1:k1", "search:", ":1:k1",
                                 "search:k1", "search:x:k1", "search:1:"])
def test_A_KEY_THAT_IS_NOT_A_SEARCH_KEY_IS_REFUSED_BEFORE_ANY_CALL(key):
    api = GeneratedRoonApi()
    with pytest.raises(ValueError):
        adapter(api).play_key("Kitchen", key)
    assert api.browsed() == []


def test_play_path_IS_THE_ONLY_ROUTE_TO_play_media_AND_PASSES_A_REAL_PATH():
    """`play_media` kept for what it is for. The pre-221 call passed
    `[kind, query]` -- `["album", "harvest"]` -- as if that were a path from the
    root; it is two words, and no core has a top-level item called "album"."""
    api = GeneratedRoonApi()
    path = ["Library", "Artists", "Neil Young", "Harvest"]
    assert adapter(api).play_path("Kitchen", path) is True
    assert api.calls == [("play_media", ("z1", path, None))]


def test_A_KEY_FROM_AN_EARLIER_SEARCH_IS_REFUSED_AND_NEVER_PLAYED():
    """**THE FAILURE THIS REFUSAL EXISTS TO PREVENT IS MUSIC NOBODY ASKED FOR.**

    A browse `item_key` is issued inside a session, and the next search sends
    `pop_all` and resets the stack -- after which the same `item_key` may
    address a different item. So the key carries the generation of the search
    that issued it and an older one is refused BEFORE any browse: a stale key
    returns a counted refusal, never a different item (brief 221 step 1).
    """
    api = GeneratedRoonApi(loads=[
        CATEGORIES, _items({"title": "Harvest", "item_key": "k1"}),
        CATEGORIES, _items({"title": "Ragged Glory", "item_key": "k1"})])
    a = adapter(api)
    (first,) = a.search("Kitchen", "harvest", "album", 1)
    (second,) = a.search("Kitchen", "ragged", "album", 1)
    #: The CORE handed back the same `item_key` for a different record, which
    #: is exactly the case that makes this unsafe rather than untidy.
    assert first["key"] == "search:1:k1" and second["key"] == "search:2:k1"

    before = len(api.browsed())
    with pytest.raises(roon.StaleKeyError) as exc:
        a.play_key("Kitchen", first["key"])
    assert len(api.browsed()) == before, "it browsed a stale key"
    assert "earlier search" in str(exc.value)
    #: AND THE CURRENT ONE STILL PLAYS, or the refusal would be a lockout.
    api._loads.append(_items({"title": "Play Now", "hint": "action",
                              "item_key": "now"}))
    assert a.play_key("Kitchen", second["key"]) is True


def test_A_SEARCH_IN_ONE_ZONE_DOES_NOT_INVALIDATE_ANOTHERS_KEY():
    """The session is per zone (`multi_session_key`), so the kitchen's search
    does not make the office's key stale. A generation shared across zones
    would turn one room's use into another room's refusal."""
    api = GeneratedRoonApi(
        zones={"z1": {"display_name": "Kitchen", "outputs": [{"output_id": "o1"}]},
               "z2": {"display_name": "Office", "outputs": [{"output_id": "o2"}]}},
        loads=[CATEGORIES, _items({"title": "a", "item_key": "k1"}),
               CATEGORIES, _items({"title": "b", "item_key": "k2"}),
               _items({"title": "Play Now", "hint": "action", "item_key": "now"})])
    a = adapter(api)
    (office,) = a.search("Office", "x", "album", 1)
    a.search("Kitchen", "y", "album", 1)
    assert a.play_key("Office", office["key"]) is True
    assert all(o["multi_session_key"] in ("z1", "z2") for o in api.browsed())


def test_EVERY_REFUSAL_THE_TOOLS_RAISE_CARRIES_A_DECLARED_SLUG():
    """The reason set is closed and declared, so a census can group by it and a
    sentence can never arrive in its place."""
    import re

    assert roon.REASON_STALE_KEY in roon.REFUSAL_REASONS
    for slug in roon.REFUSAL_REASONS:
        assert re.match(r"\A[a-z][a-z0-9_]{0,39}\Z", slug), slug
    body = roon._refusal(roon.StaleKeyError("x"))
    assert body["reason"] == roon.REASON_STALE_KEY and body["ok"] is False
    assert roon._refusal(ValueError("x"))["reason"] == roon.REASON_LIBRARY


# ==========================================================================
# 256 step 3b and 3c: three refusals out of one, and a library that
# subscripts its own timeout
# ==========================================================================
#
# Results 256's reading: in 6 of 6 post-221 `roon_search` calls the adapter
# never reached a category list. Three of them came back in ~101 ms with the
# core's own `No Results` heading; three took ~5,030 ms, which is two
# expirations of `roonapi` 0.1.6's `_request` poll (50 x 0.05 s). All six
# reported `reason: library`, so Ryan was told searching was not working at a
# moment when at least half the time it was working correctly and his library
# simply had nothing.


def test_THE_CORE_SAYING_NO_RESULTS_IS_NOT_A_FAULT():
    """`No Results` is a HEADING the core offers, not an error it raises,
    which is exactly why it was invisible: it arrived as "a category list
    with no `Tracks` heading in it" and was reported as a library fault."""
    api = GeneratedRoonApi(loads=[_items({"title": "No Results",
                                          "item_key": "cat-none"})])

    with pytest.raises(roon.NoResultsError):
        adapter(api).search("Kitchen", "a thing he does not own", "track", 5)


def test_A_CORE_THAT_DOES_NOT_ANSWER_IS_A_TIMEOUT_AND_NOT_AN_EMPTY_LIBRARY():
    """**THE DISTINCTION `_load` USED TO DESTROY.**

    `browse_load` returning None is `roonapi`'s timed-out `_request`; the old
    `_load` was `(api.browse_load(opts) or {}).get("items") or []`, so None
    and a genuine empty page both became `[]` and one value stood for "the
    core said nothing" and "the core said nothing was there".

    **287 MOVED THE BOUNDARY AND THIS ARM MOVED WITH IT**: it scripted ONE
    `None` and that is now a RETRY, not a timeout. Two are the timeout. The
    arm is kept pointed at the same distinction and the recovery it now
    shadows is its own arm below -- the pair is the point, because an arm
    that only showed the ceiling could not show that the ceiling moved.
    """
    api = GeneratedRoonApi(loads=[None, None])

    with pytest.raises(roon.BrowseTimeoutError):
        adapter(api).search("Kitchen", "anything", "track", 5)


# ------------------------------------------------- 287, the second reading


def test_A_SEARCH_THE_CORE_IS_STILL_ANSWERING_IS_RE_READ_AND_SUCCEEDS():
    """**THE WHOLE OF 287 IN ONE ARM.** The library abandons its poll on the
    first reading of the category page, the adapter asks AGAIN, the core
    answers, and the search returns his library instead of a `timeout`.

    The fixture is gx10-1's own measurement in shape: `no_results` at
    2,628 ms then `ok` at 1,711 ms for the same query, 3 min 46 s apart
    (results 286 section 3.6).
    """
    marks = roon.BrowseMarks()
    api = GeneratedRoonApi(loads=[
        None,                                   # the abandoned poll
        CATEGORIES,                             # the second reading
        _items({"title": "Harvest", "item_key": "k1"})])

    got = adapter(api).search("Kitchen", "harvest", "album", 5, marks=marks)

    assert got == [{"key": "search:1:k1", "title": "Harvest", "subtitle": ""}]
    #: THE THREE STATES, AND THIS IS THE MIDDLE ONE.
    assert marks.state == roon.BROWSE_RETRIED
    assert marks.retries == 1 and marks.abandoned == 0
    assert marks.row()[roon.BROWSE_RETRIED_KEY] is True
    #: ONE re-read, not a second search: four library calls were PLANNED
    #: (browse, load, browse, load) and the retry makes five, never six.
    assert marks.attempts == 5
    assert len(marks.ms) == 5, "every attempt's duration is on the record"


def test_THE_RE_READ_SENDS_THE_SAME_REQUEST_AND_THE_WALK_STAYS_WHERE_IT_WAS():
    """**A RETRY IS A SECOND READING, NOT A DIFFERENT QUESTION.**

    `multi_session_key` and `item_key` are not recomputed between the two
    attempts: if the retry moved the session or advanced the walk it would be
    a second browse of somewhere else, and a page from somewhere else read as
    the answer is 286 section 1.4 all over again.
    """
    api = GeneratedRoonApi(loads=[
        None, CATEGORIES,
        None, _items({"title": "Harvest", "item_key": "k1"})])

    adapter(api).search("Kitchen", "harvest", "album", 5)

    loads = [o for n, o in api.calls if n == "browse_load"]
    assert len(loads) == 4, [n for n, _ in api.calls]
    #: The pairs are IDENTICAL dicts, field for field.
    assert loads[0] == loads[1], "the category page was re-read as something else"
    assert loads[2] == loads[3], "the item page was re-read as something else"
    assert loads[0]["multi_session_key"] == loads[1]["multi_session_key"] == "z1"
    assert "item_key" not in loads[0] and "item_key" not in loads[1]


def test_THE_BROWSE_THE_SEARCH_ISSUES_IS_RE_READ_TOO_AND_ITS_NONE_WAS_INVISIBLE():
    """**286 SECTION 1.4's FAULT, PINNED.** `search` did
    `api.browse_browse(opts)` and dropped the answer, so an abandoned poll
    passed unseen and the `browse_load` after it read whatever level was
    still on the stack -- a true figure about a page and a false one about
    the call. The answer is now read, re-read once, and a second `None` is
    the timeout it always was.
    """
    api = GeneratedRoonApi(script=[None, {"list": {"count": 3}}],
                           loads=[CATEGORIES,
                                  _items({"title": "Harvest", "item_key": "k1"})])
    marks = roon.BrowseMarks()
    assert adapter(api).search("Kitchen", "harvest", "album", 5, marks=marks)
    assert marks.retries == 1

    #: And twice is the timeout, which the pre-287 code could not reach at
    #: all: it never looked at this call's answer.
    twice = GeneratedRoonApi(script=[None, None], loads=[CATEGORIES])
    with pytest.raises(roon.BrowseTimeoutError):
        adapter(twice).search("Kitchen", "harvest", "album", 5)


def test_THE_THREE_STATES_ARE_THREE_AND_NOT_ONE():
    """**THE FAULT FAMILY THIS BRIEF EXISTS TO CLOSE.** "the core said
    nothing matched", "the core was still working" and "we stopped
    listening" were one `library` refusal before 256, two after it, and the
    middle one did not exist until 287. All three are driven here, in one
    arm, and asserted DIFFERENT -- because the way they collapse is that
    nobody ever compares them side by side.
    """
    nothing = GeneratedRoonApi(loads=[_items({"title": "No Results",
                                              "item_key": "cat-none"})])
    still_working = GeneratedRoonApi(loads=[None, CATEGORIES,
                                            _items({"title": "Harvest",
                                                    "item_key": "k1"})])
    stopped = GeneratedRoonApi(loads=[None, None])

    with pytest.raises(roon.NoResultsError):
        adapter(nothing).search("Kitchen", "q", "track", 5)

    working_marks = roon.BrowseMarks()
    assert adapter(still_working).search("Kitchen", "q", "album", 5,
                                         marks=working_marks)
    assert working_marks.state == roon.BROWSE_RETRIED

    stopped_marks = roon.BrowseMarks()
    with pytest.raises(roon.BrowseTimeoutError):
        adapter(stopped).search("Kitchen", "q", "track", 5, marks=stopped_marks)
    assert stopped_marks.state == roon.BROWSE_ABANDONED

    #: The slugs the three answer with are three slugs, and the states are
    #: three states. A set of size 3 is the assertion; naming them is not.
    assert len({roon._refusal(roon.NoResultsError("a"))["reason"],
                roon._refusal(roon.BrowseTimeoutError("b"))["reason"],
                roon.BROWSE_RETRIED}) == 3
    assert len(set(roon.BROWSE_STATES)) == 3


def test_THE_CEILING_IS_TWO_READINGS_AND_IT_IS_DERIVED_FROM_THE_LIBRARYS_POLL():
    """A timeout literal is a number that must be justified by a
    measurement, and this one is the library's own constant times the
    attempts. Read here so a change to either end is a red line."""
    assert roon.BROWSE_ATTEMPTS == 2
    assert roon.BROWSE_CEILING_S == roon.BROWSE_ATTEMPTS * roon.BROWSE_POLL_S
    #: The poll this is derived from, read from the INSTALLED library rather
    #: than trusted: `_request` is `retries = 50` and `time.sleep(0.05)`.
    import inspect

    from roonapi import RoonApi as _Real

    source = inspect.getsource(_Real._request)
    assert "retries = 50" in source and "time.sleep(0.05)" in source, (
        "roonapi's poll changed; BROWSE_POLL_S is derived from it and the "
        "ceiling must be re-read, not left at a number that was true once")


def test_A_RE_READ_IS_NEVER_HANDED_AN_ACTION_TO_RE_ISSUE():
    """**THE ONE PLACE A RETRY WOULD BE DANGEROUS, AND IT IS NOT ROUTED
    THROUGH ONE.** Browsing an item whose hint is `action` IS the play. If
    the first attempt reached the core and only the ANSWER was lost, a retry
    would play the track twice -- the failure 221 built the stale-key refusal
    to prevent. `play_key`'s browses are left bare on purpose.
    """
    api = GeneratedRoonApi(loads=[
        CATEGORIES,
        _items({"title": "Harvest", "item_key": "k1"}),
        _items({"title": "Play Now", "hint": "action", "item_key": "now"})])
    a = adapter(api)
    (found,) = a.search("Kitchen", "harvest", "album", 1)
    assert a.play_key("Kitchen", found["key"]) is True

    #: THE DETECTOR IS THE SOURCE, not a count: `play_key` must contain no
    #: call to the re-reader at all, so no later edit can route its action
    #: browse through one without this going red.
    import inspect

    body = inspect.getsource(roon.RoonAdapter.play_key)
    assert "read_twice" not in body, (
        "play_key's browses walk an action; re-issuing one is a second play")
    assert "api.browse_browse(" in body or "browse_browse({" in body


# ------------------------------------------- 287, the read tool that walks


LIBRARY = _items({"title": "Library", "item_key": "lib", "hint": "list"},
                 {"title": "My Live Radio", "item_key": "radio", "hint": "list"})
ARTISTS = _items({"title": "Artists", "item_key": "art", "hint": "list"},
                 {"title": "Albums", "item_key": "alb", "hint": "list"})
TWO_ARTISTS = _items(
    {"title": "Neil Young", "subtitle": "41 Albums", "item_key": "ny",
     "hint": "list"},
    {"title": "Ninajirachi", "subtitle": "2 Albums", "item_key": "nj",
     "hint": "list"})


def test_browse_path_WALKS_AND_LISTS_AND_ITS_KEYS_ARE_KEYS_roon_play_TAKES():
    """**THE TOOL THE ROBOT REACHED FOR AND DID NOT HAVE** (results 286
    section 3.8). The walk is `play_media`'s, pointed at listing instead of
    playing, and the keys it hands back are `browse:<gen>:<item_key>` --
    which is what `_split_key` accepts, so looking and then playing is two
    tools and not one path handed to the play tool.
    """
    api = GeneratedRoonApi(loads=[LIBRARY, ARTISTS, TWO_ARTISTS])
    got = adapter(api).browse_path("Kitchen", ["Library", "Artists"])

    assert got["path"] == ["Library", "Artists"]
    assert [r["title"] for r in got["items"]] == ["Neil Young", "Ninajirachi"]
    assert [r["subtitle"] for r in got["items"]] == ["41 Albums", "2 Albums"]
    assert got["items"][1]["key"] == "browse:1:nj"
    #: THE KEY ROUND-TRIPS THROUGH THE PLAY TOOL'S OWN PARSER, which is the
    #: only thing that makes "roon_play accepts it" a fact and not a hope.
    assert roon.RoonAdapter._split_key(got["items"][1]["key"]) == ("browse", 1, "nj")

    #: Every browse it made is in the `browse` hierarchy and one Roon
    #: documents -- the root with `pop_all`, then one per path element.
    browsed = api.browsed()
    assert len(browsed) == 3
    assert [o["hierarchy"] for o in browsed] == ["browse"] * 3
    assert browsed[0]["pop_all"] is True
    assert [o.get("item_key") for o in browsed[1:]] == ["lib", "art"]


def test_browse_path_NEVER_PLAYS_AND_THE_ADAPTER_REFUSES_TO_ENTER_AN_ACTION():
    """**READ-ONLY IS A PROPERTY OF THE CODE HERE, NOT OF THE DESCRIPTION.**

    Browsing an item whose hint is `action` IS the play. A model that wrote
    `["Library", "Artists", "Neil Young", "Play Now"]` would otherwise start
    music through the tool whose whole promise is that it does not.
    """
    api = GeneratedRoonApi(loads=[
        LIBRARY, ARTISTS, TWO_ARTISTS,
        _items({"title": "Play Now", "hint": "action", "item_key": "now"},
               {"title": "Queue", "hint": "action", "item_key": "q"})])

    with pytest.raises(roon.ReadOnlyBrowseError) as caught:
        adapter(api).browse_path(
            "Kitchen", ["Library", "Artists", "Neil Young", "Play Now"])

    assert "'action'" in str(caught.value)
    assert roon._refusal(caught.value)["reason"] == roon.REASON_WOULD_PLAY
    #: AND NOTHING WAS BROWSED PAST THE REFUSAL. The action's own key never
    #: reached `browse_browse`, which is the call that would have played it.
    assert "now" not in [o.get("item_key") for o in api.browsed()]
    assert [n for n, _ in api.calls].count("play_media") == 0


def test_browse_path_ENTERS_NO_ACTION_LIST_EITHER():
    """One level above the action is still one browse away from playing."""
    api = GeneratedRoonApi(loads=[
        LIBRARY,
        _items({"title": "Shuffle", "hint": "action_list", "item_key": "s"})])

    with pytest.raises(roon.ReadOnlyBrowseError):
        adapter(api).browse_path("Kitchen", ["Library", "Shuffle"])


def test_AN_EMPTY_LEVEL_IS_AN_ANSWER_AND_NOT_A_FAULT():
    """The complement of the timeout, at the listing end: a level the core
    answered with nothing is `ok` with a count of 0, because "there is
    nothing here" is a thing the robot can say and a refusal is not."""
    api = GeneratedRoonApi(script=[{"list": {"count": 1}}, {"list": {"count": 0}}],
                           loads=[LIBRARY, _items()])
    got = adapter(api).browse_path("Kitchen", ["Library"])

    assert got["items"] == [] and got["shown"] == 0
    assert got["count"] == 0 and got["count_from"] == "core"


def test_A_PATH_THE_CORE_LACKS_NAMES_WHAT_IT_DID_OFFER():
    """`heading_missing`, with the evidence a reader needs to correct the
    path -- the same discipline 256 put on the search's absent category."""
    api = GeneratedRoonApi(loads=[LIBRARY])

    with pytest.raises(roon.HeadingMissingError) as caught:
        adapter(api).browse_path("Kitchen", ["Lirbary"])

    message = str(caught.value)
    assert "'Lirbary'" in message and "Library, My Live Radio" in message
    assert roon._refusal(caught.value)["reason"] == roon.REASON_HEADING_MISSING


def test_THE_OFFERED_LIST_IS_BOUNDED_AND_SAYS_HOW_MANY_IT_DID_NOT_NAME():
    """A level of 4,000 artists must not put 4,000 titles in one error
    string, and a truncated list that does not say it was truncated is
    evidence a reader will correct a path against wrongly."""
    many = _items(*[{"title": f"Artist {i:03d}", "item_key": f"a{i}"}
                    for i in range(60)])
    api = GeneratedRoonApi(script=[{"list": {"count": 60}}], loads=[many])

    with pytest.raises(roon.HeadingMissingError) as caught:
        adapter(api).browse_path("Kitchen", ["nobody"])

    message = str(caught.value)
    assert message.count("Artist ") == roon.BROWSE_OFFERED_MAX
    assert f"and {60 - roon.BROWSE_OFFERED_MAX} more" in message


def test_browse_path_PAGES_THE_WAY_play_media_PAGES_AND_THE_BOUND_IS_THE_CORES():
    """**A READ TOOL THAT FOUND FEWER PATHS THAN THE PLAY TOOL WOULD SEND
    THE MODEL BACK TO THE PLAY TOOL**, which is the defect 287 closes.
    `play_media` walks `PAGE_SIZE` at a time against the level's own
    `list.count`; so does this, and the page bound is that count and not a
    number chosen here.
    """
    page_one = _items(*[{"title": f"A{i}", "item_key": f"a{i}"}
                        for i in range(roon.BROWSE_PAGE)])
    page_two = _items({"title": "Ninajirachi", "item_key": "nj"})
    api = GeneratedRoonApi(
        script=[{"list": {"count": roon.BROWSE_PAGE + 1}}],
        loads=[page_one, page_two, _items({"title": "Girl EDM", "item_key": "g"})])

    got = adapter(api).browse_path("Kitchen", ["Ninajirachi"])

    assert [r["title"] for r in got["items"]] == ["Girl EDM"]
    offsets = [o["offset"] for n, o in api.calls if n == "browse_load"]
    assert offsets == [0, roon.BROWSE_PAGE, 0], offsets


def test_A_LEVEL_WHOSE_COUNT_THE_CORE_WITHHELD_IS_READ_ONCE_AND_SAYS_SO():
    """`None` and `0` are not one: the core not saying how big a level is is
    not the core calling it empty. With no count there is no ground for a
    second page, and the answer says the number came from us."""
    #: The ROOT's browse carries a count; the browse INTO `Library` does
    #: not, so the level being listed is the one the core said nothing about.
    api = GeneratedRoonApi(script=[{"list": {"count": 2}}, {"no list here": True}],
                           loads=[LIBRARY, ARTISTS])
    got = adapter(api).browse_path("Kitchen", ["Library"])

    assert got["count_from"] == "us" and got["count"] == 2
    offsets = [o["offset"] for n, o in api.calls if n == "browse_load"]
    assert offsets == [0, 0], "a withheld count must not drive a second page"


def test_browse_path_RE_READS_AND_A_SECOND_SILENCE_IS_A_TIMEOUT():
    """The retry is the walk's too, and the ceiling is the same two
    readings. Both halves driven: recovered, then abandoned."""
    marks = roon.BrowseMarks()
    recovered = GeneratedRoonApi(loads=[None, LIBRARY, ARTISTS])
    got = adapter(recovered).browse_path("Kitchen", ["Library"], marks=marks)
    assert got["shown"] == 2 and marks.state == roon.BROWSE_RETRIED

    gone = GeneratedRoonApi(script=[None, None])
    stopped = roon.BrowseMarks()
    with pytest.raises(roon.BrowseTimeoutError):
        adapter(gone).browse_path("Kitchen", ["Library"], marks=stopped)
    assert stopped.state == roon.BROWSE_ABANDONED
    assert stopped.attempts == roon.BROWSE_ATTEMPTS


def test_A_LOOK_INVALIDATES_THE_KEYS_FROM_THE_SEARCH_BEFORE_IT():
    """**THE SIDE EFFECT, ASSERTED RATHER THAN LEFT TO BE DISCOVERED.**

    The walk sends `pop_all` under the zone's `multi_session_key`, so a key
    handed out before it may no longer address what the model was shown.
    221's rule is that such a key is REFUSED, never browsed -- the failure it
    exists to prevent is music starting that nobody asked for -- so one
    generation covers both hierarchies and the refusal is the safe
    direction.
    """
    api = GeneratedRoonApi(loads=[
        CATEGORIES, _items({"title": "Harvest", "item_key": "k1"}),
        LIBRARY, ARTISTS])
    a = adapter(api)
    (found,) = a.search("Kitchen", "harvest", "album", 1)
    assert found["key"] == "search:1:k1"

    a.browse_path("Kitchen", ["Library"])

    with pytest.raises(roon.StaleKeyError):
        a.play_key("Kitchen", found["key"])


def test_EVERY_BROWSE_browse_path_MAKES_PASSES_THE_DOUBLES_CHECK():
    """The new walk is held to the same documented request set as the old
    one: `check_browse_request` runs before the double records anything, so
    an undocumented field could not reach `calls` at all."""
    api = GeneratedRoonApi(loads=[LIBRARY, ARTISTS, TWO_ARTISTS])
    adapter(api).browse_path("Kitchen", ["Library", "Artists"])
    for opts in api.browsed():
        assert set(opts) <= BROWSE_REQUEST_FIELDS, sorted(set(opts))
        assert opts["hierarchy"] in BROWSE_HIERARCHIES


def test_AN_ANSWERED_EMPTY_PAGE_IS_NOT_A_TIMEOUT():
    """The complement, and the reason `answered` asks whether the core
    REPLIED rather than whether the reply had items. An answered empty page
    is a real and different reading; folding it back into the timeout would
    undo the split one line after making it."""
    api = GeneratedRoonApi(loads=[_items()])

    with pytest.raises(roon.HeadingMissingError):
        adapter(api).search("Kitchen", "anything", "track", 5)


def test_A_MISSING_HEADING_STILL_NAMES_WHAT_THE_CORE_DID_OFFER():
    """The only one of the three that is evidence about `SEARCH_CATEGORY`,
    and no call in the record has ever produced it -- none got this far.

    **286 narrowed it to the UNOBSERVED title.** The kind asked for is
    `playlist` now rather than `track`, because `Tracks` is a word the core
    has since said to us and its absence can no longer be evidence about our
    spelling; `Playlists` is the one that still can be.
    """
    api = GeneratedRoonApi(loads=[_items({"title": "Songs", "item_key": "c1"},
                                         {"title": "Records", "item_key": "c2"})])

    with pytest.raises(roon.HeadingMissingError) as caught:
        adapter(api).search("Kitchen", "anything", "playlist", 5)

    assert "Records, Songs" in str(caught.value), "what the core offered, sorted"
    assert "'Playlists'" in str(caught.value), "and what was asked for"


def test_THREE_OF_THE_FOUR_TITLES_ARE_NOW_THE_CORES_OWN_WORDS_AND_NONE_CHANGED():
    """**286 STEP 1 OBSERVED THE PAGE 256 COULD NOT, AND THE GUESS WAS RIGHT.**

    gx10-1's probe browsed hierarchy `search` with `input: "Ninajirachi"`
    against Ryan's live core at 00:32Z on 2026-10-26 and read six items:
    `Ninajirachi` (2 Albums), `Artists`, `Albums`, `Composers`, `Tracks`,
    `Works` (results 286 section 1.6). `Tracks`, `Albums` and `Artists` match
    letter for letter, so no value here changes; `Playlists` was not on the
    page and section 1.7 is why that is NOT evidence it is misspelled -- the
    page carries only categories that have hits.
    """
    assert roon.SEARCH_CATEGORY == {"track": "Tracks", "album": "Albums",
                                    "artist": "Artists", "playlist": "Playlists"}
    assert roon.SEARCH_CATEGORY_OBSERVED == {"Tracks", "Albums", "Artists"}
    #: **AN ENTRY HERE IS A MEASUREMENT AND NOT A GUESS.** Every observed
    #: title is one of ours, and the unobserved one is named rather than
    #: quietly promoted; `Playlists` joins the set when a page carrying it is
    #: read, which no step has read.
    assert roon.SEARCH_CATEGORY_OBSERVED <= set(roon.SEARCH_CATEGORY.values())
    assert "Playlists" not in roon.SEARCH_CATEGORY_OBSERVED


#: 286, section 1.7's fourth case: a search page lists only the categories
#: that HAVE hits, so once the request carried a real query an absent heading
#: stopped meaning what `heading_missing` says it means.

A_REAL_PAGE = _items({"title": "Ninajirachi", "subtitle": "2 Albums"},
                     {"title": "Artists", "subtitle": "1 Result",
                      "item_key": "cat-artist"},
                     {"title": "Albums", "subtitle": "43 Results",
                      "item_key": "cat-album"},
                     {"title": "Composers", "subtitle": "1 Result",
                      "item_key": "cat-composer"},
                     {"title": "Tracks", "subtitle": "43 Results",
                      "item_key": "cat-track"},
                     {"title": "Works", "subtitle": "20 Results",
                      "item_key": "cat-work"})


def test_AN_OBSERVED_CATEGORY_MISSING_FROM_A_REAL_PAGE_IS_NO_RESULTS():
    """**THE FOURTH CASE, AND IT IS 256's CONFLATION IN A NEW SHAPE.**

    The page is gx10-1's measured one with `Albums` taken off it -- his
    library having no matching album. Before this the answer was
    `heading_missing`, "the core offered no 'Albums' heading", which says our
    constant is wrong when the constant is the core's own word. `Albums` is in
    `SEARCH_CATEGORY_OBSERVED`, so the absence can only be "nothing matched".
    """
    page = _items(*[i for i in A_REAL_PAGE["items"] if i["title"] != "Albums"])
    api = GeneratedRoonApi(loads=[page])

    with pytest.raises(roon.NoResultsError) as caught:
        adapter(api).search("Kitchen", "Ninajirachi", "album", 5)

    assert roon._refusal(caught.value)["reason"] == roon.REASON_NO_RESULTS
    #: **THE EVIDENCE RIDES ALONG ANYWAY**, so a title that really did go
    #: stale is still correctable from the refusal.
    assert "'Albums'" in str(caught.value) and "Composers" in str(caught.value)


def test_AN_UNOBSERVED_CATEGORY_MISSING_FROM_THE_SAME_PAGE_IS_STILL_HEADING_MISSING():
    """The complement, and the reason the split is a SET and not a date.

    `Playlists` is a word no core has ever printed for us, so its absence is
    "no playlists matched" OR "we spell it wrong" and nothing on the page
    tells them apart. Saying `no_results` here would be asserting a title we
    have never read; `heading_missing` keeps it falsifiable, and the
    discriminator is a search whose results DO include a playlist.
    """
    api = GeneratedRoonApi(loads=[A_REAL_PAGE])

    with pytest.raises(roon.HeadingMissingError) as caught:
        adapter(api).search("Kitchen", "Ninajirachi", "playlist", 5)

    assert roon._refusal(caught.value)["reason"] == roon.REASON_HEADING_MISSING
    assert "'Playlists'" in str(caught.value)


def test_AN_OBSERVED_CATEGORY_THAT_IS_ON_THE_PAGE_IS_STILL_ENTERED():
    """The positive control the two above need: the new branch must not have
    turned a page that HAS the heading into a refusal."""
    api = GeneratedRoonApi(loads=[
        A_REAL_PAGE,
        _items({"title": "Ninajirachi", "subtitle": "2 Albums",
                "item_key": "k1"})])
    got = adapter(api).search("Kitchen", "Ninajirachi", "artist", 5)
    assert got == [{"key": "search:1:k1", "title": "Ninajirachi",
                    "subtitle": "2 Albums"}]
    assert api.browsed()[1]["item_key"] == "cat-artist"


@pytest.mark.parametrize(("exc", "slug"), [
    (roon.NoResultsError("x"), roon.REASON_NO_RESULTS),
    (roon.BrowseTimeoutError("x"), roon.REASON_TIMEOUT),
    (roon.HeadingMissingError("x"), roon.REASON_HEADING_MISSING),
    (roon.StaleKeyError("x"), roon.REASON_STALE_KEY),
    (LookupError("x"), roon.REASON_LIBRARY),
])
def test_EACH_REFUSAL_GETS_ITS_OWN_SLUG_AND_THE_ORDER_IS_BY_SPECIFICITY(exc, slug):
    """All four new classes are `LookupError`s, so a dispatch written against
    the base would swallow every one of them back into `library` -- the
    single reason this step exists to split. The bare `LookupError` arm is
    the one that proves the fallthrough still works."""
    assert roon._refusal(exc)["reason"] == slug
    assert slug in roon.REFUSAL_REASONS


def test_ROON_PLAY_TURNS_THE_LIBRARYS_OWN_TYPEERROR_INTO_A_TIMEOUT():
    """256 step 3c. `roonapi/roonapi.py:597` is
    `self.browse_browse(opts)["list"]["count"]`, and `browse_browse` returns
    None when its poll expires -- so a core that did not answer reaches us as
    `TypeError: 'NoneType' object is not subscriptable`. All six `roon_play`
    calls in the record carry it. Reported as `library` it reads like our
    bug; it is the core not answering."""
    class TimingOut(GeneratedRoonApi):
        def play_media(self, zone_or_output_id, path, action=None,
                       report_error=True):
            raise TypeError("'NoneType' object is not subscriptable")

    with pytest.raises(roon.BrowseTimeoutError) as caught:
        adapter(TimingOut()).play_path("Kitchen", ["Library", "Artists"])

    assert roon._refusal(caught.value)["reason"] == roon.REASON_TIMEOUT
    #: **THE ORIGINAL IS CHAINED, NOT DISCARDED.** The catch is narrow -- one
    #: library call, `TypeError` only -- but a genuine type error in our own
    #: arguments must stay readable in the traceback rather than be
    #: relabelled out of existence.
    assert isinstance(caught.value.__cause__, TypeError)


def test_NO_FILE_IN_BRAIN_SRC_CARRIES_AN_INVALID_ESCAPE_IN_A_DOCSTRING():
    """256 step 3b's passengers, and they rode along because a pin's AST scan
    surfaced them: `console/perception_views.py` and `context/blocks.py` each
    held a `[LOOK:(\\w+)]` in a NON-RAW docstring. Harmless today, a
    SyntaxWarning on 3.12, a SyntaxError on a later one.

    Fixed by making those docstrings RAW rather than by escaping the
    backslash: escaping changes the text a reader sees, and the text is a
    regex somebody is meant to be able to copy.
    """
    import ast
    import pathlib
    import warnings

    offenders = []
    for path in sorted(pathlib.Path(roon.__file__).resolve().parents[2].rglob("*.py")):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", SyntaxWarning)
            ast.parse(path.read_text(), filename=str(path))
        offenders += [f"{path.name}: {w.message}" for w in caught
                      if issubclass(w.category, SyntaxWarning)]

    assert offenders == [], offenders


# ------------------------------------- 292, what a search does inside a storm


def test_292_A_SEARCH_INSIDE_A_SOCKET_STORM_IS_A_timeout_AND_NOT_library():
    """**THE STORM'S SHAPE AT THIS BOUNDARY IS TWO `None`s, NOT AN EXCEPTION.**

    Read from the installed library rather than assumed: when the socket is
    down `RoonApiWebSocket.send_request` logs `Connection is not (yet)
    ready!` and returns False, and `RoonApi._request` then polls
    `self._roonsocket.results.get(False)` for its 2.5 s and returns None. So
    every Roon call inside the storm Ryan met on 2026-10-26 looked exactly
    like an abandoned poll, which 287's second reading turns into a
    `timeout` and 256 kept out of `library`.

    This arm exists because 292's brief asks for it in so many words, and
    the answer is that NOTHING HAD TO CHANGE for it: the naming 256 and 287
    landed already covers the storm. Pinned here so a later edit cannot take
    it back without saying so.
    """
    import inspect

    from roonapi import roonapisocket

    send = inspect.getsource(roonapisocket.RoonApiWebSocket.send_request)
    assert "Connection is not (yet) ready!" in send and "return False" in send

    api = GeneratedRoonApi(script=[None, None])
    with pytest.raises(roon.BrowseTimeoutError) as caught:
        adapter(api).search("Kitchen", "anything", "album", 5)
    assert roon._refusal(caught.value)["reason"] == roon.REASON_TIMEOUT
