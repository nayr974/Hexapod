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
    assert first["search_input"] == "harvest"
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
    makes the FIRST live call diagnostic.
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
    """
    api = GeneratedRoonApi(loads=[None])

    with pytest.raises(roon.BrowseTimeoutError):
        adapter(api).search("Kitchen", "anything", "track", 5)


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
    and no call in the record has ever produced it -- none got this far."""
    api = GeneratedRoonApi(loads=[_items({"title": "Songs", "item_key": "c1"},
                                         {"title": "Records", "item_key": "c2"})])

    with pytest.raises(roon.HeadingMissingError) as caught:
        adapter(api).search("Kitchen", "anything", "track", 5)

    assert "Records, Songs" in str(caught.value), "what the core offered, sorted"
    assert "'Tracks'" in str(caught.value), "and what was asked for"


def test_THE_FOUR_CATEGORY_TITLES_ARE_STILL_UNOBSERVED_AND_UNCHANGED():
    """**3b DOES NOT GUESS.** There is no successful search page anywhere in
    the record, so the core has never told us what it calls these headings.
    `SEARCH_CATEGORY` is neither confirmed nor refuted and is left exactly as
    221 wrote it; what 3b fixes is the reporting, not the titles."""
    assert roon.SEARCH_CATEGORY == {"track": "Tracks", "album": "Albums",
                                    "artist": "Artists", "playlist": "Playlists"}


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
