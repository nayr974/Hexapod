"""BRIEF 856: asked for an artist, it finds the albums wherever Roon lists them.

Ryan, 12-06: "the robot still hasn't been able to play an album and still
keeps shuffling music"; the robot had said "It started shuffling them ...
their page in Roon has no albums on it at all". Decision 258 (brief 658):
asked for an artist it plays an album and names it; it shuffles only when
asked.

THE RECORD (gx10-1 `tool_calls`, read mode=ro on 12-06): since 658 landed
every artist ask (rows 12058 `The Distillers`, 14706 `Kruder & Dorfmeister`)
ended in `Shuffle`. Both search hits read "0 Albums"; neither artist is in
`Library > Artists` (rows 14248, 14259; K&D row 12477) -- they are the
streaming service's artists -- and entering the hit gave the one-item repeat
(8 browse calls) whose entry is only `Shuffle` and `Start Radio`. Their
albums are never under the artist in the search hierarchy: the search's own
`Albums` category lists them, the library's rows with a plain artist
subtitle and the service's with Roon's link markup `[[id|Name]]` (rows 1367
`Queens of the Stone Age`, 1399 `Atlas Sound`, 3652).

THE WIRING UNDER TEST: `RoonAdapter._play_artist_album` reads every page of
the artist's level (`_load_level`), enters a heading level when the page is
headings rather than albums (`_albums_under`), and failing both searches
`Albums` for the artist (`_play_searched_album`: library first, then the
service); it plays the album by `_play_album_now` (`Play Album`, then its
`Play Now`). No album anywhere is `NoAlbumError` -> `no_album`, and nothing
is fired. NOTHING HERE PLAYS MUSIC OR REACHES A CORE.
"""

from __future__ import annotations

import asyncio

from brain.integrations import roon
from brain.integrations.base import IntegrationStatus

from .test_658_it_plays_an_album_not_a_shuffle import (
    ALBUM_ACTIONS,
    ARTIST_ACTIONS,
    ERA_VULGARIS_PAGE,
)
from .test_roon_adapter_against_the_library import GeneratedRoonApi, _items, adapter
from .test_roon_music_skill import SEARCH_PAGE

KD = "Kruder & Dorfmeister"

#: Row 14706: the search's `Artists` hit, "0 Albums" (the service's artist).
KD_RESULTS = _items(
    {"title": KD, "subtitle": "0 Albums", "item_key": "ar-kd", "hint": "list"})
#: Entering it: the one-item repeat, and entering that: `Shuffle`,
#: `Start Radio` (row 14706's `offered`, count 2; 8 browse calls in all).
KD_REPEAT = _items(
    {"title": KD, "subtitle": "", "item_key": "rp-kd", "hint": "list"})

#: The search's `Albums` rows for the artist, in the shape of rows 1367 and
#: 1399: the service's subtitles carry Roon's link markup.
KD_ALBUMS = _items(
    {"title": "The K&D Sessions", "subtitle": f"[[51|{KD}]]",
     "item_key": "sa-kd1", "hint": "list"},
    {"title": "Kruder Edits", "subtitle": "[[77|Someone Else]]",
     "item_key": "sa-x", "hint": "list"},
    {"title": "DJ-Kicks", "subtitle": f"[[51|{KD}]]",
     "item_key": "sa-kd2", "hint": "list"})
SESSIONS_REPEAT = _items(
    {"title": "The K&D Sessions", "subtitle": KD, "item_key": "sr-kd1",
     "hint": "list"})

#: A search page that answered with no `Albums` heading (row 14254/14255's
#: shape for an artist with tracks only): the core lists only categories
#: with hits (results 286 section 1.7).
NO_ALBUMS_SEARCH_PAGE = _items(
    {"title": "Artists", "item_key": "cat-artist", "hint": "list"},
    {"title": "Tracks", "subtitle": "12 Results", "item_key": "cat-track",
     "hint": "list"})


def browsed(api):
    return [o.get("item_key") for o in api.browsed()]


def fired(api):
    """The item keys that were ACTIONS -- every key the fixtures name `x-` or
    `s-` is an action row, so this is what would have played."""
    return [k for k in browsed(api) if str(k or "").startswith(("x-", "s-"))]


def kd_service_api(albums=KD_ALBUMS):
    return GeneratedRoonApi(loads=[
        SEARCH_PAGE, KD_RESULTS, KD_REPEAT, ARTIST_ACTIONS,
        SEARCH_PAGE, albums, SESSIONS_REPEAT, ERA_VULGARIS_PAGE,
        ALBUM_ACTIONS])


# ------------------------------------------- the recorded failure, row 14706


def test_A_SERVICE_ARTIST_WITH_0_ALBUMS_PLAYS_AN_ALBUM_FROM_THE_SEARCH():
    api = kd_service_api()
    marks = roon.BrowseMarks()
    got = adapter(api).play_music("Kitchen", KD, "artist", marks=marks)

    assert got["action"] == roon.ACTION_PLAY_NOW
    assert got[roon.ALBUM_KEY] == "The K&D Sessions"
    assert got[roon.ARTIST_KEY] == KD
    assert got[roon.FOUND_IN_KEY] == roon.FOUND_SERVICE
    assert got[roon.SAY_KEY] == f"playing The K&D Sessions by {KD}"
    assert roon.WHY_KEY not in got
    #: The artist, its repeat (NOT `Shuffle`), then the album search, the
    #: album, its repeat, `Play Album`, `Play Now` -- and nothing else fired.
    assert browsed(api) == [None, "cat-artist", "ar-kd", "rp-kd",
                            None, "cat-album", "sa-kd1", "sr-kd1",
                            "pal-ev", "x-now"]
    assert fired(api) == ["x-now"]
    assert marks.row()[roon.ACTION_FIRED_KEY] == roon.ACTION_PLAY_NOW


def test_THE_LIBRARYS_ALBUM_COMES_BEFORE_THE_SERVICES():
    albums = _items(
        {"title": "The K&D Sessions", "subtitle": f"[[51|{KD}]]",
         "item_key": "sa-kd1", "hint": "list"},
        {"title": "G-Stoned", "subtitle": KD, "item_key": "la-kd",
         "hint": "list"})
    api = GeneratedRoonApi(loads=[
        SEARCH_PAGE, KD_RESULTS, KD_REPEAT, ARTIST_ACTIONS,
        SEARCH_PAGE, albums, _items({"title": "G-Stoned", "subtitle": KD,
                                     "item_key": "lr-kd", "hint": "list"}),
        ERA_VULGARIS_PAGE, ALBUM_ACTIONS])
    got = adapter(api).play_music("Kitchen", KD, "artist")
    assert got[roon.ALBUM_KEY] == "G-Stoned"
    assert got[roon.FOUND_IN_KEY] == roon.FOUND_LIBRARY
    assert browsed(api)[6] == "la-kd"


def test_A_ROW_BY_ANOTHER_ARTIST_IS_NEVER_THE_PICK():
    """`Kruder Edits` by `Someone Else` matched the words, not the artist."""
    albums = _items(
        {"title": "Kruder Edits", "subtitle": "[[77|Someone Else]]",
         "item_key": "sa-x", "hint": "list"},
        {"title": "The Green River Distillers Live", "subtitle":
         "[[78|The Green River Distillers]]", "item_key": "sa-y", "hint": "list"})
    api = kd_service_api(albums)
    got = asyncio.run(_tool(api)({"zone": "Kitchen", "query": KD,
                                  "type": "artist"}, None))
    assert got["ok"] is False and got["reason"] == roon.REASON_NO_ALBUM
    assert fired(api) == []


# ----------------------------------- albums one level down, or on page two


def test_ALBUMS_UNDER_A_HEADING_ONE_LEVEL_DOWN_PLAY_THE_MAIN_ONES_FIRST():
    page = _items(
        {"title": "Play Artist", "item_key": "pa-n", "hint": "action_list"},
        {"title": "Appearances", "subtitle": "", "item_key": "h-app",
         "hint": "list"},
        {"title": "Main Albums", "subtitle": "", "item_key": "h-main",
         "hint": "list"},
        {"title": "Singles & EPs", "subtitle": "", "item_key": "h-sing",
         "hint": "list"})
    main = _items(
        {"title": "Harvest", "subtitle": "Neil Young", "item_key": "al-h",
         "hint": "list"},
        {"title": "Zuma", "subtitle": "Neil Young", "item_key": "al-z",
         "hint": "list"})
    api = GeneratedRoonApi(loads=[
        SEARCH_PAGE, _items({"title": "Neil Young", "subtitle": "40 Albums",
                             "item_key": "ar-n", "hint": "list"}),
        page, main, ERA_VULGARIS_PAGE, ALBUM_ACTIONS])
    got = adapter(api).play_music("Kitchen", "Neil Young", "artist")
    assert got[roon.ALBUM_KEY] == "Harvest"
    assert got[roon.FOUND_IN_KEY] == roon.FOUND_ARTIST_PAGE
    assert browsed(api) == [None, "cat-artist", "ar-n", "h-main", "al-h",
                            "pal-ev", "x-now"]


def test_A_HEADING_THAT_HOLDS_NOTHING_IS_STEPPED_BACK_FROM_AND_THE_NEXT_ENTERED():
    page = _items(
        {"title": "Play Artist", "item_key": "pa-n", "hint": "action_list"},
        {"title": "Albums", "subtitle": "", "item_key": "h-alb", "hint": "list"},
        {"title": "Appearances", "subtitle": "", "item_key": "h-app",
         "hint": "list"})
    api = GeneratedRoonApi(loads=[
        SEARCH_PAGE, _items({"title": "Neil Young", "item_key": "ar-n",
                             "hint": "list"}),
        page, _items(),
        _items({"title": "The Last Waltz", "subtitle": "The Band",
                "item_key": "al-lw", "hint": "list"}),
        ERA_VULGARIS_PAGE, ALBUM_ACTIONS])
    got = adapter(api).play_music("Kitchen", "Neil Young", "artist")
    assert got[roon.ALBUM_KEY] == "The Last Waltz"
    sent = api.browsed()
    assert [o.get("item_key") for o in sent][3:] == [
        "h-alb", None, "h-app", "al-lw", "pal-ev", "x-now"]
    assert sent[4].get("pop_levels") == 1


def test_AN_ALBUM_ON_THE_SECOND_PAGE_OF_THE_ARTIST_IS_READ():
    singles = [{"title": f"Song {n} - Single", "subtitle": "Neil Young",
                "item_key": f"s{n}", "hint": "list"} for n in range(99)]
    first = _items({"title": "Play Artist", "item_key": "pa-n",
                    "hint": "action_list"}, *singles)
    second = _items({"title": "Harvest", "subtitle": "Neil Young",
                     "item_key": "al-h", "hint": "list"})
    #: The browse into the artist states the level's count: 101 rows.
    api = GeneratedRoonApi(
        script=[{"list": {"count": 6}}, {"list": {"count": 1}},
                {"list": {"count": 101}}],
        loads=[SEARCH_PAGE, _items({"title": "Neil Young", "item_key": "ar-n",
                                    "hint": "list"}),
               first, second, ERA_VULGARIS_PAGE, ALBUM_ACTIONS])
    got = adapter(api).play_music("Kitchen", "Neil Young", "artist")
    assert got[roon.ALBUM_KEY] == "Harvest"
    assert got[roon.CHOSEN_BY_KEY] == roon.CHOSEN_MAIN
    loads = [o for n, o in api.calls if n == "browse_load"]
    assert [o.get("offset") for o in loads[2:4]] == [0, roon.BROWSE_PAGE]


# ------------------------------------------- no album: no shuffle, it asks


def _tool(api):
    tools = {t.name: t for t in roon.build_transport(
        IntegrationStatus(name="roon"), "h:9330", adapter(api))}
    return tools["roon_play_music"].executor


def test_AN_ARTIST_WITH_NO_ALBUM_ANYWHERE_IS_NOT_SHUFFLED_AND_THE_ROBOT_ASKS():
    api = GeneratedRoonApi(loads=[
        SEARCH_PAGE, _items({"title": "The Distillers", "subtitle": "0 Albums",
                             "item_key": "ar-d", "hint": "list"}),
        _items({"title": "The Distillers", "item_key": "rp-d", "hint": "list"}),
        ARTIST_ACTIONS, NO_ALBUMS_SEARCH_PAGE])
    got = asyncio.run(_tool(api)({"zone": "Kitchen", "query": "The Distillers",
                                  "type": "artist"}, None))
    assert got["ok"] is False
    assert got["reason"] == roon.REASON_NO_ALBUM
    assert roon.REASON_NO_ALBUM in roon.REFUSAL_REASONS
    assert "ask" in got["text"] and "Nothing was played" in got["text"]
    assert fired(api) == [], "nothing was started"
    assert got[roon.ACTION_FIRED_KEY] is None
    #: The page it stopped on rides the row: `Shuffle`, `Start Radio`.
    assert [o["title"] for o in got["offered"]] == ["Shuffle", "Start Radio"]


def test_SHUFFLE_X_STILL_SHUFFLES_THE_SERVICE_ARTIST():
    api = GeneratedRoonApi(loads=[SEARCH_PAGE, KD_RESULTS, KD_REPEAT,
                                  ARTIST_ACTIONS])
    got = adapter(api).play_music("Kitchen", KD, "artist", shuffle=True)
    assert got["action"] == roon.ACTION_SHUFFLE
    assert got[roon.SAY_KEY] == f"shuffling {KD}"
    assert browsed(api) == [None, "cat-artist", "ar-kd", "rp-kd", "s-shuffle"]


def test_THE_PROMPT_NO_LONGER_SAYS_A_NO_ALBUM_ARTIST_SHUFFLES():
    import pathlib

    body = (pathlib.Path(__file__).resolve().parents[2]
            / "prompts" / "TOOLS.md").read_text()
    assert "If the artist has no albums\nit shuffles" not in body
    assert "`no_album`" in body
