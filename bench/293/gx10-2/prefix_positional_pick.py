"""293 part 1: the PRE-FIX `play_key` picks its action by POSITION.

**WHAT THIS DOES AND DOES NOT CLAIM.** It does not claim a play on Ryan's
core went wrong: the planning session's 04:28Z correction withdrew that
reading (row 1187 was an ARTIST query whose page genuinely holds `Shuffle`
and `Start Radio`; row 1190 played the album `Harvest` through this walk).
What it shows is that the pre-fix choice is the page's ORDER and nothing
else, so it is right only while every core lists the right action first.

Run from the worktree with the four src dirs on PYTHONPATH:

    python bench/293/gx10-2/prefix_positional_pick.py <pre-fix roon.py>

The pre-fix module is loaded from a file (`git show HEAD:...`) under the
package name it expects, so its relative imports resolve and the fixed file
in the tree is not what is being driven.
"""
from __future__ import annotations

import importlib.util
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tests"))
from rules.test_roon_adapter_against_the_library import (  # noqa: E402
    CATEGORIES, GeneratedRoonApi, _items)

#: Row 1187's page, as gx10-1 read it off Ryan's turn r2807ffffddba
#: (`type: artist`, query "something good"): two actions, no `Play Now`.
ROW_1187_ARTIST_ACTIONS = _items(
    {"title": "Shuffle", "item_key": "a-shuffle", "hint": "action"},
    {"title": "Start Radio", "item_key": "a-radio", "hint": "action"})

#: The SAME four titles results 290 section 2.7 measured on a track, in a
#: different order. Nothing pins the order -- `Play Now` was at index 0 in
#: all three of gx10-1's runs, which is why a positional pick was green.
TRACK_ACTIONS_REORDERED = _items(
    {"title": "Start Radio", "item_key": "a-radio", "hint": "action"},
    {"title": "Queue", "item_key": "a-queue", "hint": "action"},
    {"title": "Play Now", "item_key": "a-now", "hint": "action"},
    {"title": "Add Next", "item_key": "a-next", "hint": "action"})


def load(path: str):
    """The pre-fix module, under the package name its imports need."""
    name = "brain.integrations._roon_prefix"
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    mod.__package__ = "brain.integrations"
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def fired(roon, actions) -> str:
    api = GeneratedRoonApi(loads=[
        CATEGORIES,
        _items({"title": "Harvest", "item_key": "k1"}),
        _items({"title": "Harvest", "item_key": "k1r", "hint": "action_list"}),
        actions])
    a = roon.RoonAdapter("h", 9330, "t", api=api)
    (found,) = a.search("Kitchen", "harvest", "album", 1)
    returned = a.play_key("Kitchen", found["key"])
    by_key = {i["item_key"]: i["title"] for i in actions["items"]}
    return f"{by_key.get(api.browsed()[-1].get('item_key'), '?')} (returned {returned})"


def main() -> int:
    roon = load(sys.argv[1])
    print(f"module under test: {roon.__file__}")
    print(f"  row 1187's artist page  -> {fired(roon, ROW_1187_ARTIST_ACTIONS)}")
    print(f"  290's four, reordered   -> {fired(roon, TRACK_ACTIONS_REORDERED)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
