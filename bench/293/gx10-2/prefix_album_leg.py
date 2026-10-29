"""293's album leg: the PRE-FIX one-call walk cannot play an artist or reach
an `action_list` that has siblings, and the fixed one does both.

**WHAT THIS CLAIMS.** Three pages, two of them measured off Ryan's own core
(results 293's 11.4a part): row 1187's artist action page (`Shuffle`,
`Start Radio`, no `Play Now`) and row 1188's artist page (`Play Artist`,
hint `action_list`, among 19 siblings hint `list`, 20 by the core's count).
The third is an album's level 3, which NOBODY HAS READ -- 290 section 2.10
asked for it and 290 step 4's probe stopped at the extension approval -- so
it wears row 1188's measured shape and claims to be nothing else.

Run from the worktree with the four src dirs on PYTHONPATH:

    python bench/293/gx10-2/prefix_album_leg.py <pre-fix roon.py> [fixed roon.py]

Each module is loaded from a FILE under the package name it expects, so the
file in the tree is not what is being driven unless it is named.
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tests"))
from rules.test_roon_adapter_against_the_library import (  # noqa: E402
    GeneratedRoonApi, _items)
from rules.test_roon_music_skill import (  # noqa: E402
    ALBUMS_LEVEL_1, ALBUM_LEVEL_2, ALBUM_LEVEL_3_SHAPED_LIKE_1188,
    ROW_1187_ARTIST_ACTIONS, ROW_1188_ARTIST_PAGE, SEARCH_PAGE, TRACK_ACTIONS)

from prefix_positional_pick import load  # noqa: E402

#: The one-item repeat the search hierarchy hands back (results 290 2.7).
ARTIST_RESULT = _items({"title": "Neil Young", "item_key": "ar1",
                        "hint": "list"})
ARTIST_REPEAT = _items({"title": "Neil Young", "item_key": "ar1r",
                        "hint": "action_list"})

CASES = {
    "row 1188: Play Artist among 19 list siblings":
        ("artist", "Neil Young",
         [SEARCH_PAGE, ARTIST_RESULT, ROW_1188_ARTIST_PAGE, TRACK_ACTIONS]),
    "row 1187: an artist page offering only Shuffle":
        ("artist", "Neil Young",
         [SEARCH_PAGE, _items({"title": "Neil Young", "item_key": "ar1",
                               "hint": "action_list"}), ARTIST_REPEAT,
          ROW_1187_ARTIST_ACTIONS]),
    "an album's level 3, shaped like row 1188 (UNMEASURED)":
        ("album", "Ninajirachi",
         [SEARCH_PAGE, ALBUMS_LEVEL_1, ALBUM_LEVEL_2,
          ALBUM_LEVEL_3_SHAPED_LIKE_1188, TRACK_ACTIONS]),
}


def drive(roon, kind: str, query: str, loads: list) -> str:
    api = GeneratedRoonApi(loads=[dict(p) for p in loads])
    marks = roon.BrowseMarks()
    a = roon.RoonAdapter("h", 9330, "t", api=api)
    try:
        got = a.play_music("Kitchen", query, kind, marks=marks)
    except Exception as exc:  # noqa: BLE001 - the refusal IS the reading
        return (f"{type(exc).__name__}: {exc} "
                f"[offered={marks.row().get('offered')}]")
    said = got.get("say", "(no say key)")
    return (f"PLAYED {got['action']!r} on {got['title']!r} -- {said} "
            f"[fired={marks.row().get('action_fired')}]")


def main() -> int:
    for path in sys.argv[1:]:
        roon = load(path)
        print(f"module under test: {roon.__file__}")
        for name, (kind, query, loads) in CASES.items():
            print(f"  {name}\n    -> {drive(roon, kind, query, loads)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
