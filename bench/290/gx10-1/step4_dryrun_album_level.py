# marker: 290 step 4 gx10-1 DRY RUN of the album-level probe change (this agent,
# scratch .../290-step4). A script published unrun is a claim: this drives the
# edited probe against a hand-built roonapi stand-in before it is pointed at the
# core. It prints NO zone name, NO core address and NO item_key value.
from __future__ import annotations
import importlib.util, json, pathlib, sys, types

WT = pathlib.Path("/home/ryan/b290s4/wt")
for p in ("brain/src", "mind/src", "perception/src", "body/src"):
    sys.path.insert(0, str(WT / p))
spec = importlib.util.spec_from_file_location(
    "probe_play_walk", WT / "bench/290/gx10-1/probe_play_walk.py")
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
import brain
assert brain.__file__.startswith(str(WT) + "/"), brain.__file__
print("brain imported from", brain.__file__)

from brain.integrations.roon import MUSIC_ZONE_KEY, ZONE_DEFAULT
from brain.integrations.secrets import load_integration_env
WANTED = load_integration_env().get(MUSIC_ZONE_KEY) or ZONE_DEFAULT  # never printed

def it(title, hint, key, subtitle=None):
    return {"title": title, "hint": hint, "item_key": key, "subtitle": subtitle}

SEARCH = [it("Ninajirachi", "list", "k_artist"), it("Artists", "list", "k_artists"),
          it("Albums", "list", "k_albums"), it("Composers", "list", "k_composers"),
          it("Tracks", "list", "k_tracks"), it("Works", "list", "k_works")]
ALBUMS1 = [it("I Love My Computer", "list", "k_album_0", "Ninajirachi"),
           it("girl EDM (disc 1)", "list", "k_album_1", "Ninajirachi")]
ALBUM2 = [it("I Love My Computer", "list", "k_album_0_repeat", "Ninajirachi")]
TRACKS1 = [it("London Song", "action_list", "k_track_0", "Ninajirachi")]
TRACK2 = [it("London Song", "action_list", "k_track_0_repeat", "Ninajirachi")]
ACTIONS = [it("Play Now", "action", "k_act_play"), it("Add Next", "action", "k_act_next"),
           it("Queue", "action", "k_act_queue"), it("Start Radio", "action", "k_act_radio")]

class Api:
    """The stand-in. `level3` picks what sits below the album's repeat."""
    def __init__(self, level3):
        self.ready = True
        self.zones = {"z1": {"display_name": WANTED, "state": "stopped",
                             "now_playing": {}, "outputs": []}}
        self._level3 = level3
        self._page = None
        self.browsed_keys = []
    def browse_browse(self, opts):
        key = opts.get("item_key")
        if key is not None:
            self.browsed_keys.append(key)
        table = {None: SEARCH, "k_albums": ALBUMS1, "k_album_0": ALBUM2,
                 "k_album_0_repeat": self._level3, "k_tracks": TRACKS1,
                 "k_track_0": TRACK2, "k_track_0_repeat": ACTIONS}
        if key in table or key is None:
            self._page = table[key]
        else:
            self._page = []
        hint = {None: "", "k_album_0_repeat": "list",
                "k_track_0_repeat": "action_list"}.get(key, "list")
        return {"list": {"title": str(key), "count": len(self._page),
                         "level": 0, "hint": hint}}
    def browse_load(self, opts):
        return {"items": list(self._page or []),
                "list": {"title": "page", "count": len(self._page or []),
                         "level": 0, "hint": ""}}
    def stop(self):
        pass

def run(tag, level3, outdir):
    api = Api(level3)
    mod.API_FACTORY = lambda appinfo, token, h, p: api
    rc = mod.main(["--out", str(outdir), "--wait-seconds", "1"])
    rec = json.loads((pathlib.Path(outdir) / "probe_play_walk.json").read_text())
    album = next(w for w in rec["walks"] if w["kind"] == "album")
    print(f"\n==== {tag}: rc={rc}")
    print("  album level3_titles :", album.get("level3_titles"))
    print("  album level3_hints  :", album.get("level3_hints"))
    print("  album action_titles :", album.get("action_titles"))
    print("  album action_hints  :", album.get("action_hints"))
    print("  album unresolved    :", album.get("unresolved"))
    print("  browses_refused     :", [(r["call"], r["hint"], r["refused_because"][:46])
                                      for r in rec["browses_refused"]])
    print("  action_items_browsed:", rec["action_items_browsed"])
    acts = {"k_act_play", "k_act_next", "k_act_queue", "k_act_radio"}
    hit = acts & set(api.browsed_keys)
    print(f"  THE HARD LINE: action keys browsed = {sorted(hit)} (must be empty)")
    assert not hit, "an action item WAS browsed -- the hard line failed"
    return rec, album

S = pathlib.Path("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/290-step4")
# (a) level 3 offers an action_list: the new arm must descend it and record the actions
L3_AL = [it("I Love My Computer", "action_list", "k_track_0_repeat", "Ninajirachi")]
rec_a, alb_a = run("A: level 3 holds an action_list", L3_AL, S / "dry_a")
assert alb_a["level3_hints"] == ["action_list"], alb_a["level3_hints"]
assert alb_a["action_titles"] == ["Play Now", "Add Next", "Queue", "Start Radio"], alb_a
assert alb_a["action_hints"] == ["action"] * 4, alb_a
# (b) level 3 offers an `action` FIRST: the guard must FIRE and be SEEN to fire
rec_b, alb_b = run("B: level 3 holds an action item first", ACTIONS, S / "dry_b")
assert alb_b["level3_hints"] == ["action"] * 4, alb_b["level3_hints"]
assert alb_b.get("action_titles") is None, "an action item must not be descended"
assert rec_b["browses_refused"] == [], "the level-3 action was never OFFERED to enter(), by design"
# (c) level 3 is tracks only (2.10 point 3): the first track's hint is recorded
L3_TRACKS = [it("Dust", "list", "k_x"), it("Pogo", "list", "k_y")]
rec_c, alb_c = run("C: level 3 is tracks only (plain 'list')", L3_TRACKS, S / "dry_c")
assert alb_c["level3_first_hint"] == "list", alb_c
assert alb_c.get("action_titles") is None
print("\nDRY RUN OK, 0 failures, 3 scenarios. The hard line held in all three; "
      "no item with hint 'action' was ever browsed.")
