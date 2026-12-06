"""BRIEF 658 (decision 258): asked for an artist, it plays an album.

Ryan: "when playing music the robot still always defaults to shuffling an
artist. I want it to play an album by default, not shuffle unless directly
asked."

THE WIRING UNDER TEST:

* `RoonAdapter.play_music` asked for an ARTIST with the default action and
  no `shuffle` goes to `_play_artist_album`: the artist's page, its albums
  (hint `list`, in the core's order), ONE album (`_pick_album`: one he has
  played before, most played, tie to most recent; else the first main album
  -- singles, EPs, compilations and live records passed over where the
  title says so; else the first), that album's `Play Album` level
  (`_album_actions`, entered BY TITLE among its tracks' action lists) and
  its `Play Now`, once. `say` names the album.
* An artist page with no albums no longer shuffles (brief 856): the
  search's `Albums` is read, and none there is `no_album`, nothing fired.
* `roon_play_music`'s `shuffle` (boolean, true only when his words say
  shuffle or mix) is validated at the boundary: anything but a boolean, or
  a shuffle with another verb, is refused `bad_shuffle` and nothing is
  browsed. Radio is `action: "Start Radio"`, as before.
* The history is `mind.music.albums_played`: the scrobble rows (and
  `state.mind.music`) plus the `roon_play_music` play rows in `tool_calls`.
* An `intend ... play` reaches the same executor, so it gets the same
  default; TOOLS.md's `intend` row tells the model to keep his "shuffle" in
  `do`.

THE PAGES ARE RECORDED, from `tool_calls` on gx10-1 (read-only, 2026-11-26):
row 1369/1370 (`Queens of the Stone Age`'s artist page: `Play Artist` and
four albums, count 5), row 1207 (`Era Vulgaris`'s album page: `Play Album`
then its tracks, ALL hint `action_list`, count 12), row 1315 (`Addicted (The
Remixes)`, the same shape, refused `action_missing` by the old walk), row
1394 (`Akusmi`: an album's subtitle is the artist), row 6062 (`Foy Vance`,
"0 Albums", which reached `Shuffle`/`Start Radio`, count 2). The one level
no row holds is the action level BELOW `Play Album`: it is built from the
code's shape (the measured track actions plus `Shuffle`, FIRST, so a pick by
position would shuffle). NOTHING HERE PLAYS MUSIC OR REACHES A CORE.
"""

from __future__ import annotations

import asyncio
import pathlib
import time

import pytest
from brain.integrations import roon
from brain.integrations.base import IntegrationStatus
from brain.store import Store
from brain.tools import ToolContext

from mind import music as music_engine

from .test_roon_adapter_against_the_library import GeneratedRoonApi, _items, adapter
from .test_roon_music_skill import SEARCH_PAGE

QOTSA = "Queens of the Stone Age"

#: The search's `Artists` results: one artist, its count as Roon words it.
QOTSA_RESULTS = _items(
    {"title": QOTSA, "subtitle": "4 Albums", "item_key": "ar-q", "hint": "list"})

#: Rows 1369/1370: `Play Artist` then the albums, count 5, in the core's order.
QOTSA_PAGE = _items(
    {"title": "Play Artist", "subtitle": "", "item_key": "pa-q",
     "hint": "action_list"},
    {"title": "Era Vulgaris", "subtitle": QOTSA, "item_key": "al-ev",
     "hint": "list"},
    {"title": "...Like Clockwork", "subtitle": QOTSA, "item_key": "al-lc",
     "hint": "list"},
    {"title": "Songs for the Deaf", "subtitle": QOTSA, "item_key": "al-sd",
     "hint": "list"},
    {"title": "Villains", "subtitle": QOTSA, "item_key": "al-vi",
     "hint": "list"})

#: Row 1207: an album's page is `Play Album` among its TRACKS, and every track
#: is an `action_list` too -- the shape the single-action-list rule refuses.
ERA_VULGARIS_PAGE = _items(
    {"title": "Play Album", "subtitle": "", "item_key": "pal-ev",
     "hint": "action_list"},
    {"title": "1. Turnin' on the Screw", "subtitle": QOTSA, "item_key": "t-1",
     "hint": "action_list"},
    {"title": "2. Sick, Sick, Sick", "subtitle": QOTSA, "item_key": "t-2",
     "hint": "action_list"},
    {"title": "3. I'm Designer", "subtitle": QOTSA, "item_key": "t-3",
     "hint": "action_list"})

#: Built from the code's shape (no row holds this level): `Shuffle` FIRST.
ALBUM_ACTIONS = _items(
    {"title": "Shuffle", "item_key": "x-shuffle", "hint": "action"},
    {"title": "Play Now", "item_key": "x-now", "hint": "action"},
    {"title": "Add Next", "item_key": "x-next", "hint": "action"},
    {"title": "Queue", "item_key": "x-queue", "hint": "action"},
    {"title": "Start Radio", "item_key": "x-radio", "hint": "action"})

#: Row 6062: `Foy Vance`, "0 Albums": the page holds `Play Artist` alone, and
#: the walk into it answered `Shuffle` and `Start Radio`, count 2.
FOY_RESULTS = _items(
    {"title": "Foy Vance", "subtitle": "0 Albums", "item_key": "ar-f",
     "hint": "list"})
FOY_PAGE = _items(
    {"title": "Play Artist", "subtitle": "", "item_key": "pa-f",
     "hint": "action_list"})
ARTIST_ACTIONS = _items(
    {"title": "Shuffle", "item_key": "s-shuffle", "hint": "action"},
    {"title": "Start Radio", "item_key": "s-radio", "hint": "action"})

#: Row 1315: an album asked for by name, `Play Album` among three tracks.
ADDICTED_RESULTS = _items(
    {"title": "Addicted (The Remixes)", "subtitle": "Shaun Frank",
     "item_key": "al-ad", "hint": "list"})
ADDICTED_REPEAT = _items(
    {"title": "Addicted (The Remixes)", "subtitle": "Shaun Frank",
     "item_key": "al-adr", "hint": "list"})
ADDICTED_PAGE = _items(
    {"title": "Play Album", "item_key": "pal-ad", "hint": "action_list"},
    {"title": "1. Addicted", "item_key": "t-a1", "hint": "action_list"},
    {"title": "2. Addicted (Dzeko Remix)", "item_key": "t-a2",
     "hint": "action_list"},
    {"title": "3. Addicted (Midnight Kids Remix)", "item_key": "t-a3",
     "hint": "action_list"})


def browsed_keys(api):
    return [o.get("item_key") for o in api.browsed()]


def qotsa_api(page=QOTSA_PAGE):
    return GeneratedRoonApi(loads=[SEARCH_PAGE, QOTSA_RESULTS, page,
                                   ERA_VULGARIS_PAGE, ALBUM_ACTIONS])


def artist_actions_api():
    """The artist's page, then `Play Artist`'s own actions (rows 6062/6064)."""
    return GeneratedRoonApi(loads=[SEARCH_PAGE, QOTSA_RESULTS, QOTSA_PAGE,
                                   ARTIST_ACTIONS])


def tools(adapter_obj):
    return {t.name: t for t in roon.build_transport(
        IntegrationStatus(name="roon"), "h:9330", adapter_obj)}


def run_tool(adapter_obj, args, ctx=None):
    return asyncio.run(tools(adapter_obj)["roon_play_music"].executor(args, ctx))


# ---------------------------------------------------------- the album leg


def test_AN_ARTIST_PLAYS_ONE_ALBUM_FROM_ITS_OWN_Play_Now_AND_SAYS_WHICH():
    api = qotsa_api()
    marks = roon.BrowseMarks()
    got = adapter(api).play_music("Kitchen", QOTSA, "artist", marks=marks)

    assert got["action"] == roon.ACTION_PLAY_NOW
    assert got[roon.ALBUM_KEY] == "Era Vulgaris"
    assert got[roon.ARTIST_KEY] == QOTSA
    assert got[roon.CHOSEN_BY_KEY] == roon.CHOSEN_MAIN
    assert got[roon.SAY_KEY] == f"playing Era Vulgaris by {QOTSA}"
    assert roon.WHY_KEY not in got
    #: The artist, its page, the album, ITS `Play Album` (by title, among
    #: three track action lists), then `Play Now` -- never `Play Artist`.
    assert browsed_keys(api) == [None, "cat-artist", "ar-q", "al-ev",
                                 "pal-ev", "x-now"]
    assert marks.row()[roon.ACTION_FIRED_KEY] == roon.ACTION_PLAY_NOW


def test_ONE_HE_HAS_PLAYED_BEFORE_WINS_OVER_THE_FIRST_LISTED():
    history = [
        #: Not this artist's: a title collision by another artist is ignored.
        {"album": "Villains", "artist": "Someone Else", "plays": 9, "last": 3.0},
        {"album": "Songs for the Deaf", "artist": QOTSA, "plays": 4, "last": 2.0},
        {"album": "Era Vulgaris", "artist": QOTSA, "plays": 1, "last": 9.0},
    ]
    api = GeneratedRoonApi(loads=[SEARCH_PAGE, QOTSA_RESULTS, QOTSA_PAGE,
                                  ERA_VULGARIS_PAGE, ALBUM_ACTIONS])
    got = adapter(api).play_music("Kitchen", QOTSA, "artist", history=history)
    assert got[roon.ALBUM_KEY] == "Songs for the Deaf"
    assert got[roon.CHOSEN_BY_KEY] == roon.CHOSEN_PLAYED
    assert browsed_keys(api)[3] == "al-sd"


def test_SINGLES_EPS_COMPILATIONS_AND_LIVE_RECORDS_ARE_PASSED_OVER():
    page = _items(
        {"title": "Play Artist", "item_key": "pa-n", "hint": "action_list"},
        {"title": "Live Rust", "subtitle": "Neil Young", "item_key": "n1",
         "hint": "list"},
        {"title": "Heart of Gold - Single", "subtitle": "Neil Young",
         "item_key": "n2", "hint": "list"},
        {"title": "Greatest Hits", "subtitle": "Neil Young", "item_key": "n3",
         "hint": "list"},
        {"title": "The Loner - EP", "subtitle": "Neil Young", "item_key": "n4",
         "hint": "list"},
        {"title": "Sugar Mountain (Live at Canterbury House 1968)",
         "subtitle": "Neil Young", "item_key": "n5", "hint": "list"},
        {"title": "Harvest", "subtitle": "Neil Young", "item_key": "n6",
         "hint": "list"})
    api = GeneratedRoonApi(loads=[SEARCH_PAGE, _items(
        {"title": "Neil Young", "item_key": "ar-n", "hint": "list"}), page,
        ERA_VULGARIS_PAGE, ALBUM_ACTIONS])
    got = adapter(api).play_music("Kitchen", "Neil Young", "artist")
    assert browsed_keys(api)[3] == "n6"
    assert got[roon.ALBUM_KEY] == "Harvest"
    assert got[roon.SAY_KEY] == "playing Harvest by Neil Young"
    #: And a page of nothing BUT those still plays an album, the first.
    only_live = _items(page["items"][0], page["items"][1])
    api = GeneratedRoonApi(loads=[SEARCH_PAGE, _items(
        {"title": "Neil Young", "item_key": "ar-n", "hint": "list"}), only_live,
        ERA_VULGARIS_PAGE, ALBUM_ACTIONS])
    got = adapter(api).play_music("Kitchen", "Neil Young", "artist")
    assert got[roon.ALBUM_KEY] == "Live Rust"
    assert got[roon.CHOSEN_BY_KEY] == roon.CHOSEN_FIRST


def test_AN_ARTIST_WITH_NO_ALBUMS_IS_NOT_SHUFFLED_UNASKED():
    """658 shuffled here and said why; brief 856 (his 12-06 report) takes
    that fallback away: an artist page with no albums is followed by the
    search's `Albums`, and an answer with none is `NoAlbumError` -- nothing
    fired, the robot asks him."""
    no_albums = _items(
        {"title": "Artists", "item_key": "cat-artist", "hint": "list"},
        {"title": "Tracks", "item_key": "cat-track", "hint": "list"})
    api = GeneratedRoonApi(loads=[SEARCH_PAGE, FOY_RESULTS, FOY_PAGE,
                                  no_albums])
    with pytest.raises(roon.NoAlbumError):
        adapter(api).play_music("Kitchen", "Foy Vance", "artist")
    assert browsed_keys(api) == [None, "cat-artist", "ar-f", None]


def test_SHUFFLE_ONLY_WHEN_ASKED_AND_RADIO_ONLY_BY_ITS_TITLE():
    api = artist_actions_api()
    got = adapter(api).play_music("Kitchen", QOTSA, "artist", shuffle=True)
    assert got["action"] == roon.ACTION_SHUFFLE
    assert got[roon.SAY_KEY] == f"shuffling {QOTSA}"
    #: Through `Play Artist`, not an album.
    assert browsed_keys(api)[3:] == ["pa-q", "s-shuffle"]
    api = artist_actions_api()
    got = adapter(api).play_music("Kitchen", QOTSA, "artist", "Start Radio")
    assert got["action"] == "Start Radio"
    assert browsed_keys(api)[3:] == ["pa-q", "s-radio"]


def test_AN_ALBUM_ASKED_FOR_BY_NAME_ENTERS_Play_Album_AMONG_ITS_TRACKS():
    """Row 1315: the old walk refused this page `action_missing`."""
    api = GeneratedRoonApi(loads=[SEARCH_PAGE, ADDICTED_RESULTS,
                                  ADDICTED_REPEAT, ADDICTED_PAGE, ALBUM_ACTIONS])
    got = adapter(api).play_music("Kitchen", "Addicted", "album")
    assert got["action"] == roon.ACTION_PLAY_NOW
    assert browsed_keys(api) == [None, "cat-album", "al-ad", "al-adr",
                                 "pal-ad", "x-now"]


# ----------------------------------------------------------- the boundary


@pytest.mark.parametrize("args", [
    {"shuffle": "yes"}, {"shuffle": 1}, {"shuffle": None},
    {"shuffle": True, "action": "Start Radio"},
])
def test_A_MALFORMED_SHUFFLE_IS_REFUSED_AT_THE_BOUNDARY(args):
    api = qotsa_api()
    got = run_tool(adapter(api), {"zone": "Kitchen", "query": QOTSA,
                                  "type": "artist", **args})
    assert got["ok"] is False and got["reason"] == roon.REASON_BAD_SHUFFLE
    assert roon.REASON_BAD_SHUFFLE in roon.REFUSAL_REASONS
    assert api.browsed() == [], "nothing was browsed"


def test_A_MALFORMED_ACTION_IS_REFUSED_TOO():
    api = qotsa_api()
    got = run_tool(adapter(api), {"zone": "Kitchen", "query": QOTSA,
                                  "type": "artist", "action": "Shuffle"})
    assert got["ok"] is False and got["reason"] == roon.REASON_BAD_ACTION
    assert api.browsed() == []


def test_THE_TOOL_DECLARES_shuffle_AND_ITS_ANSWER_NAMES_THE_ALBUM():
    spec = tools(adapter(qotsa_api()))["roon_play_music"].parameters
    assert spec["properties"][roon.SHUFFLE_ARG]["type"] == "boolean"
    assert roon.SHUFFLE_ARG not in spec["required"]
    got = run_tool(adapter(qotsa_api()), {"zone": "Kitchen", "query": QOTSA,
                                          "type": "artist"})
    assert got["ok"] is True and got[roon.ALBUM_KEY] == "Era Vulgaris"
    assert got[roon.SAY_KEY] == f"playing Era Vulgaris by {QOTSA}"
    got = run_tool(adapter(artist_actions_api()),
                   {"zone": "Kitchen", "query": QOTSA, "type": "artist",
                    "shuffle": True})
    assert got["ok"] is True and got["action"] == roon.ACTION_SHUFFLE


# ------------------------------------------------------------- the history


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def scrobble(store, title, album, at, artist=QOTSA):
    music_engine.scrobble(store, {"state": "playing", "title": title,
                                  "artist": artist, "album": album}, at)


def test_ALBUMS_PLAYED_IS_MOST_PLAYED_THEN_MOST_RECENT(store):
    now = time.time()
    #: Two plays each of two albums, Era Vulgaris's the more recent; one of a
    #: third, newest of all.
    scrobble(store, "a", "Songs for the Deaf", now - 5000)
    scrobble(store, "b", "Era Vulgaris", now - 4000)
    scrobble(store, "c", "Songs for the Deaf", now - 3000)
    scrobble(store, "d", "Era Vulgaris", now - 2000)
    scrobble(store, "e", "Villains", now - 1000)
    got = music_engine.albums_played(store)
    assert [r["album"] for r in got] == ["Era Vulgaris", "Songs for the Deaf",
                                         "Villains"]
    assert [r["plays"] for r in got] == [2, 2, 1]
    #: A play row counts as a play: one album started, one more for Villains,
    #: and a refused one counts for nothing.
    for result in ({"ok": True, "type": "album", "title": "Villains",
                    "subtitle": QOTSA},
                   {"ok": True, "type": "artist", "album": "Villains",
                    "artist": QOTSA},
                   {"ok": False, "type": "album", "title": "...Like Clockwork"}):
        store.append("tool_calls", {"run_id": "r1", "name": "roon_play_music",
                                    "arguments": {}, "result": result,
                                    "ms": 1, "error": None}, writer="test")
    got = music_engine.albums_played(store)
    assert got[0]["album"] == "Villains" and got[0]["plays"] == 3
    assert "...Like Clockwork" not in [r["album"] for r in got]


def test_THE_EXECUTOR_READS_HIS_HISTORY_OFF_THE_STORE(store):
    now = time.time()
    scrobble(store, "a", "Villains", now - 300)
    scrobble(store, "b", "Villains", now - 200)
    api = GeneratedRoonApi(loads=[SEARCH_PAGE, QOTSA_RESULTS, QOTSA_PAGE,
                                  ERA_VULGARIS_PAGE, ALBUM_ACTIONS])
    got = run_tool(adapter(api), {"zone": "Kitchen", "query": QOTSA,
                                  "type": "artist"}, ToolContext(store=store))
    assert got["ok"] is True and got[roon.ALBUM_KEY] == "Villains"
    assert got[roon.CHOSEN_BY_KEY] == roon.CHOSEN_PLAYED
    assert browsed_keys(api)[3] == "al-vi"


# ---------------------------------------------------------------- intend


def test_AN_INTEND_PLAY_KEEPS_HIS_SHUFFLE_AND_GETS_THE_SAME_DEFAULT():
    """An intention's `play` is carried out by a turn calling the same
    `roon_play_music`, so its default is the album; what it must not lose is
    his word for anything else, which lives in `do` and nowhere else."""
    body = (pathlib.Path(__file__).resolve().parents[2]
            / "prompts" / "TOOLS.md").read_text()
    row = next(line for line in body.splitlines() if line.startswith("| `intend`"))
    assert "a play of an artist is an album" in row
    assert '"shuffle"' in row and '"radio"' in row
    from mind import intentions

    assert intentions.refusal("play Neil Young on shuffle", "he_arrives") is None
    made = intentions.intention_for("play Neil Young on shuffle", "he_arrives",
                                    now=time.time(), source="turn:r1")
    assert "shuffle" in str(made.get("text") or made.get("do") or "")


def test_THE_SHUFFLE_COMMENTS_ARE_GONE_FROM_THE_CODE_AND_THE_PROMPT():
    src = pathlib.Path(roon.__file__).read_text()
    assert "shuffling an artist IS how an artist plays" not in src
    assert "Shuffle, which IS how an artist plays" not in src
    body = (pathlib.Path(__file__).resolve().parents[2]
            / "prompts" / "TOOLS.md").read_text()
    assert "IS how an artist plays" not in body
    assert "An artist plays an album, not a shuffle." in body
