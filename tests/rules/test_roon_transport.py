"""TASK 215: the robot plays music, behind pairing and closed schemas.

**Serves `docs/architecture/personality.md` section 9** (the tools the robot
is offered, and the integrations they sit behind). Ryan, 2026-10-17 05:17Z,
asked why the robot cannot control Home Assistant or play music; the house
half was two credential lines (215 step 0, gx10-1), and this is the music
half.

Every arm fakes the ADAPTER and never `roonapi`. A test that faked the
library would be asserting our idea of someone else's package -- the
hand-written-stub fault at a dependency boundary -- so the seam is one small
class and everything above it is driven for real here.
"""

from __future__ import annotations

import asyncio
import os
import pathlib
import stat

import pytest
from brain.integrations import roon
from brain.integrations.base import IntegrationStatus
from brain.integrations.secrets import IntegrationEnv

#: A token that would be unmistakable in a row, a log line or a prompt. The
#: privacy arm greps for it.
FIXTURE_TOKEN = "roon-token-ZZQQ-must-never-appear-anywhere"

ZONES = [
    {"zone": "Office", "state": "playing", "title": "Teardrop", "artist": "Massive Attack"},
    {"zone": "Office Bath", "state": "stopped", "title": "", "artist": ""},
    {"zone": "Kitchen", "state": "paused", "title": "Alright", "artist": "Kendrick Lamar"},
]


class FakeAdapter:
    """The seam, faked. Records what it was asked, refuses what it should."""

    def __init__(self, *, zones=None, fail: str = "", retried: bool = False) -> None:
        self._zones = list(ZONES if zones is None else zones)
        self.calls: list[tuple] = []
        self.fail = fail
        self.retried = retried

    def _maybe_fail(self, what: str) -> None:
        if self.fail == what:
            raise RuntimeError(f"the core dropped the {what} call")

    def zones(self):
        self._maybe_fail("zones")
        return list(self._zones)

    def close(self) -> bool:
        """292: the holder's reaper. Mirrored here because the guard below
        asserts this fake carries every public method the real adapter has,
        and a double that is silently one method behind is how a production
        signature goes unexercised."""
        self.calls.append(("close",))
        self.closed = getattr(self, "closed", 0) + 1
        return True

    def zone_names(self):
        return [z["zone"] for z in self.zones()]

    #: BRIEF 510: the link and the asked read, mirrored for the guard below.
    def link(self):
        return {"state": roon.LINK_LINKED, "why": ""}

    def wait_ready(self, wait_s=roon.REGISTER_WAIT_S):
        """609: the readiness gate every tool passes first. Up, and not
        recorded in `calls`, which the arms read as the tool's own calls."""
        del wait_s
        return self.link()

    def listen(self, fn):
        self.calls.append(("listen",))

    def ask_zones(self):
        self._maybe_fail("zones")
        return list(self._zones)

    def ask_now_playing(self, zone):
        return self.now_playing(zone)

    def cached_now_playing(self, zone):
        for row in self._zones:
            if row["zone"] == zone:
                return {"state": row["state"], "title": row["title"],
                        "artist": row["artist"], "album": "", "zone": zone}
        return None

    def now_playing(self, zone):
        self.calls.append(("now_playing", zone))
        for row in self._zones:
            if row["zone"] == zone:
                return {"state": row["state"], "title": row["title"],
                        "artist": row["artist"], "album": "", "zone": zone}
        return None

    #: TASK 221: these mirror `RoonAdapter`'s post-221 surface -- `search` takes
    #: the ZONE (the first-in-the-listing pick is gone) and `play` is split into
    #: a key route and a root-path route. The hand-written fake is kept HERE
    #: because this file's subject is the six tools' shapes and refusals; that
    #: it matches the real adapter at all is asserted by
    #: `test_THE_FAKE_ADAPTER_CARRIES_EVERY_METHOD_THE_TOOLS_CALL` below, and
    #: whether the real adapter's calls into `roonapi` exist is a different
    #: question answered in `test_roon_adapter_against_the_library.py`.
    #: 287: `marks` is keyword-only on the real adapter and the executor
    #: passes one on every call, so the fake takes it the same way. It also
    #: WRITES to it on demand (`retries`), because an arm that asserts the
    #: tool answer carries the retry needs a seam that can produce one
    #: without a library.
    def search(self, zone, query, kind, limit, *, marks=None):
        self.calls.append(("search", zone, query, kind, limit))
        self._mark(marks)
        return [{"key": f"search:k{i}", "title": f"{query} {i}", "subtitle": ""}
                for i in range(limit)]

    #: 293 step 2: `title_filter` and `start` are keyword-only on the real
    #: adapter and the executor passes BOTH on every call, so the fake takes
    #: them the same way -- a double one argument behind is how a production
    #: signature goes unexercised (the `*, writer:` lesson, CLAUDE.md).
    def browse_path(self, zone, path, limit=roon.BROWSE_LIST_DEFAULT, *,
                    marks=None, title_filter="", start=0):
        self.calls.append(("browse_path", zone, list(path), limit,
                           title_filter, start))
        self._mark(marks)
        rows = [{"key": f"browse:1:b{i}", "title": f"level {i}",
                 "subtitle": "", "hint": "list"} for i in range(min(limit, 3))]
        if title_filter:
            rows = [r for r in rows if title_filter.lower() in r["title"].lower()]
        rows = rows[start:]
        return {"path": [str(x) for x in path], "count": 3,
                "count_from": "core", "shown": len(rows), "items": rows,
                "start": start, "filter": title_filter,
                "scanned": 3, "more": False}

    def _mark(self, marks):
        if marks is not None and self.retried:
            marks.attempts += 2
            marks.retries += 1
            marks.ms.extend([2500, 400])

    #: 293's amendment: keyword-only `marks`, the production signature. A
    #: double a keyword short swallows the real call as a `TypeError` inside
    #: the executor's blanket `except` and reports a polite refusal, which is
    #: how a `tool_call` row went unwritten for a month (CLAUDE.md, 256).
    #: `test_EVERY_FAKE_PLAY_METHOD_CARRIES_THE_REAL_SIGNATURE` pins it.
    def play_key(self, zone, key, *, marks=None):
        self.calls.append(("play_key", zone, key))
        self._mark(marks)
        if marks is not None:
            marks.action_fired = roon.ACTION_PLAY_NOW
            marks.note_offered([{"title": roon.ACTION_PLAY_NOW,
                              "hint": "action"}])
        return True

    #: 293: the one-call play. Mirrored with the real signature, keyword-only
    #: `marks` included, and answering the dict shape the executor spreads
    #: into its result rather than a bare True -- `play_key`'s bare True is
    #: the thing 293 replaced.
    def play_music(self, zone, query, kind, action=roon.ACTION_PLAY_NOW, *,
                   marks=None, shuffle=False, history=()):
        self.calls.append(("play_music", zone, query, kind, action))
        self.play_kwargs = {"shuffle": shuffle, "history": list(history)}
        self._mark(marks)
        if self.fail == "play_music_unconfirmed":
            raise roon.PlayUnconfirmedError("sent and not answered")
        return {"title": f"{query} 0", "subtitle": "an artist",
                "action": action, "action_state": roon.ACTION_CONFIRMED}

    #: Not a tool's call, but `test_THE_FAKE_ADAPTER_CARRIES_EVERY_METHOD`
    #: counts every public method on the real class, and `walk_to_actions`
    #: is public because the one-call play's own arms drive it directly.
    def walk_to_actions(self, api, opts, zid, hierarchy, title, marks):
        raise AssertionError("the tools never call the walk directly")

    def play_path(self, zone, path):
        self.calls.append(("play_path", zone, list(path)))
        return True

    def transport(self, zone, action):
        self.calls.append(("transport", zone, action))
        return True

    def volume(self, zone, percent):
        self.calls.append(("volume", zone, percent))
        return True

    #: 318: the level the restore aims at. `None` is a fixed-volume endpoint or
    #: a zone with no output -- absent, never a zero -- and the arm below
    #: asserts this fake carries every method the tools call, which is how this
    #: one came to be written at all.
    def zone_volume(self, zone):
        self.calls.append(("zone_volume", zone))
        for row in self._zones:
            if row["zone"] == zone:
                return int(row.get("volume", 35))
        return None


def tools(adapter=None, *, cap: int = roon.VOLUME_CAP_DEFAULT):
    return {t.name: t for t in roon.build_transport(
        IntegrationStatus(name="roon"), "h:9330", adapter or FakeAdapter(),
        volume_cap=cap)}


def call(tool, **args):
    return asyncio.run(tool.executor(args, None))


# ------------------------------------------------------------------ arm (a)


def test_EVERY_TRANSPORT_TOOL_HAS_A_CLOSED_SCHEMA():
    """T6's rule, which is the whole reason the wrapper could not come across.

    RRRobot's `roon` tool was `bash .../roon.sh <args>` with a free-form argv.
    Asserted over EVERY tool rather than spot-checked, so a seventh tool
    cannot arrive open.
    """
    for name, tool in tools().items():
        assert tool.parameters["additionalProperties"] is False, name
        assert tool.parameters["type"] == "object", name
        for prop, spec in tool.parameters["properties"].items():
            assert "type" in spec, f"{name}.{prop} has no type"


def test_THE_HAPPY_PATH_OF_EACH_TOOL():
    a = FakeAdapter()
    t = tools(a)
    assert call(t["roon_zones"])["zones"][0]["zone"] == "Office"
    got = call(t["roon_now_playing"], zone="Office")
    assert got["ok"] and got["playing"]["title"] == "Teardrop"
    assert call(t["roon_search"], zone="Kitchen", query="Kendrick",
                type="artist")["ok"]
    assert call(t["roon_browse"], zone="Kitchen",
                path=["Library", "Artists"])["ok"]
    assert call(t["roon_play"], zone="Kitchen", key="search:k0")["ok"]
    assert call(t["roon_play"], zone="Kitchen",
                path=["Library", "Artists", "Neil Young"])["ok"]
    assert call(t["roon_transport"], zone="Kitchen", action="pause")["ok"]
    #: 929: 40 is above the robot's own 10, so it is HIS turn's call here.
    from brain.tools.registry import ToolContext
    assert asyncio.run(t["roon_volume"].executor(
        {"zone": "Kitchen", "percent": 40}, ToolContext(turn_source="voice")))["ok"]
    assert ("play_key", "Kitchen", "search:k0") in a.calls
    assert ("play_path", "Kitchen", ["Library", "Artists", "Neil Young"]) in a.calls


def test_AN_UNKNOWN_ZONE_IS_REFUSED_AND_THE_ZONES_ARE_NAMED():
    got = call(tools()["roon_now_playing"], zone="Attic")
    assert got["ok"] is False and "Attic" in got["error"] and "Kitchen" in got["error"]


def test_AN_AMBIGUOUS_ZONE_IS_REFUSED_RATHER_THAN_GUESSED():
    """**CHOOSING SILENTLY IS HOW MUSIC STARTS IN THE WRONG ROOM.**

    `Office` and `Office Bath` both contain "Off", and the model can ask again
    with a longer name in one turn. The candidates are named so it can.
    """
    got = call(tools()["roon_play"], zone="Off", key="search:k0")
    assert got["ok"] is False
    assert "Office" in got["error"] and "Office Bath" in got["error"]
    #: AND AN EXACT MATCH WINS OVER A SUBSTRING, so the zone literally called
    #: `Office` is reachable even though it is a prefix of another.
    assert call(tools()["roon_play"], zone="Office", key="search:k0")["ok"]


def test_A_VOLUME_OVER_THE_CAP_IS_REFUSED_AND_NOT_CLAMPED():
    """**A CLAMP WOULD ANSWER "DONE" TO A REQUEST IT DID NOT CARRY OUT.**

    The model would then have no way to tell a loud room from a capped one,
    which is the report-the-attempt-not-the-result fault at a tool boundary.
    """
    a = FakeAdapter()
    got = call(tools(a, cap=70)["roon_volume"], zone="Kitchen", percent=95)
    assert got["ok"] is False and "70" in got["error"]
    assert a.calls == [], "the cap let the call through and then reported a refusal"
    #: AND THE SCHEMA SAYS SO TOO, so a well-behaved model never sends it.
    assert tools(cap=70)["roon_volume"].parameters["properties"]["percent"]["maximum"] == 70


@pytest.mark.parametrize("action", ["eject", "", "PAUSE"])
def test_AN_UNKNOWN_TRANSPORT_ACTION_IS_REFUSED(action):
    got = call(tools()["roon_transport"], zone="Kitchen", action=action)
    assert got["ok"] is False and "action must be one of" in got["error"]


def test_THE_ENUMS_AND_THE_DISPATCH_CANNOT_DRIFT():
    """The verbs are DATA, so the schema's enum IS the executor's allowlist."""
    t = tools()
    assert (t["roon_transport"].parameters["properties"]["action"]["enum"]
            == list(roon.TRANSPORT_ACTIONS))
    assert (t["roon_search"].parameters["properties"]["type"]["enum"]
            == list(roon.SEARCH_TYPES))


def test_A_CORE_THAT_DROPS_THE_CALL_IS_A_REFUSAL_AND_NEVER_A_RAISE():
    """A Roon outage costs a refusal, never the turn it was asked during."""
    got = call(tools(FakeAdapter(fail="zones"))["roon_zones"])
    assert got["ok"] is False and "RuntimeError" in got["error"]


# ------------------------------------------------------------- 287, the tools


def test_roon_browse_IS_READ_ONLY_AT_THE_REGISTRY_AND_roon_play_IS_NOT():
    """**THE FLAG THE REGISTRY ENFORCES, not the description's promise.**

    `read_only` is what `ToolRegistry` refuses a write on (177, live since
    2026-10-17), so the read tool declaring it is the enforcement and the
    sentence in its description is only the explanation.
    """
    t = tools()
    assert t["roon_browse"].read_only is True
    assert t["roon_play"].read_only is False
    assert t["roon_transport"].read_only is False and t["roon_volume"].read_only is False
    #: The family is the same, so the pairing gate that offers one offers both.
    assert t["roon_browse"].family == roon.FAMILY


def test_roon_browse_TELLS_THE_MODEL_IT_IS_THE_WAY_TO_LOOK_AND_roon_play_POINTS_AT_IT():
    """**286 SECTION 3.8 IS A DESCRIPTION PROBLEM AS WELL AS A MISSING TOOL.**

    The robot said "Trying the library path direct instead" and called
    `roon_play` with a path, because `roon_play`'s description was the only
    one in the family that mentioned a path at all. Both descriptions now
    name the other, so the moment a search fails the model is reading a
    sentence that points at the read tool.
    """
    t = tools()
    assert "roon_browse" in t["roon_play"].description, (
        "the play tool's description must send the model to the read tool; "
        "it was the only path-walking tool in the family and it got used as one")
    browse = t["roon_browse"].description.lower()
    assert "without playing" in browse and "cannot" in browse
    assert "roon_play" in t["roon_browse"].description


def test_THE_BROWSE_PATH_IS_CHECKED_BEFORE_THE_ZONE_IS_EVEN_RESOLVED():
    """A path that is not a list is `bad_path`, like `roon_play`'s, and the
    adapter is never reached: an argument this wrong is ours to refuse."""
    a = FakeAdapter()
    got = call(tools(a)["roon_browse"], zone="Kitchen", path="Library")
    assert got["ok"] is False and got["reason"] == roon.REASON_BAD_PATH
    assert a.calls == [], "the adapter was called with a refused path"


def test_AN_ABSENT_PATH_IS_THE_TOP_OF_THE_LIBRARY_AND_NOT_A_REFUSAL():
    """The root is the one level a model can ask for without knowing
    anything, which is exactly the state it is in when a search failed."""
    a = FakeAdapter()
    got = call(tools(a)["roon_browse"], zone="Kitchen")
    assert got["ok"] is True and got["path"] == []
    assert ("browse_path", "Kitchen", [], roon.BROWSE_LIST_DEFAULT,
            "", 0) in a.calls


def test_THE_RETRY_RIDES_ON_THE_TOOL_ANSWER_OF_BOTH_READ_TOOLS():
    """**287: `browse_retried` IS THE CENSUS SURFACE AND IT IS A BOOLEAN.**

    The registry copies it onto the `tool_call` ledger row
    (`tests/rules/test_tool_call_row.py`), so a count of "how often the
    ceiling was approached" is one query. Driven on BOTH read tools and on
    the un-retried control, because a flag that is always True counts
    nothing.
    """
    calm, slow = FakeAdapter(), FakeAdapter(retried=True)
    for name, args in (("roon_search", {"query": "x", "type": "album"}),
                       ("roon_browse", {"path": ["Library"]})):
        quiet = call(tools(calm)[name], zone="Kitchen", **args)
        assert quiet[roon.BROWSE_RETRIED_KEY] is False
        assert quiet[roon.BROWSE_STATE_KEY] == roon.BROWSE_ANSWERED

        again = call(tools(slow)[name], zone="Kitchen", **args)
        assert again["ok"] is True, "a retry that recovered is not a failure"
        assert again[roon.BROWSE_RETRIED_KEY] is True
        assert again[roon.BROWSE_STATE_KEY] == roon.BROWSE_RETRIED
        #: BOTH durations, which is what says the first reading was abandoned
        #: at the poll and the second answered inside it.
        assert again[roon.BROWSE_MS_KEY] == [2500, 400]


def test_A_REFUSAL_CARRIES_THE_MARKS_TOO_SO_A_TIMEOUT_HAS_A_COST():
    """A `timeout` that cost one reading and one that cost four are
    different faults; a marks block that appeared only on success could not
    tell them apart, and the refusal is the row worth counting."""
    t = tools(FakeAdapter(retried=True))
    got = call(t["roon_search"], zone="nowhere at all", query="x", type="album")
    assert got["ok"] is False and got["reason"] == roon.REASON_BAD_ZONE
    assert roon.BROWSE_RETRIED_KEY in got and roon.BROWSE_STATE_KEY in got


# ------------------------------------------------------------------ arm (b)


def test_UNPAIRED_OFFERS_roon_status_ALONE_AND_SAYS_WHAT_IS_WANTED(tmp_path):
    """(b) The core answers and the extension is not enabled.

    That is neither "working" nor "down", and it read as one of the two
    before this task: a third state exists so the robot can say what it is
    waiting for instead of reporting a fault.
    """
    env = IntegrationEnv({"ROON_CORE": "1.2.3.4",
                          "ROON_TOKEN_FILE": str(tmp_path / "absent")})
    integration = build_absent_safe(env)
    names = [t.name for t in integration.families[roon.FAMILY]()]
    assert names == ["roon_status"], names
    assert integration.status.line == roon.UNPAIRED_LINE
    assert integration.status.detail == roon.UNPAIRED_DETAIL
    assert "enabled" in roon.UNPAIRED_LINE.lower()


def build_absent_safe(env, *, adapter=None):
    async def never(*_a, **_k):
        raise AssertionError("the probe must not run in these arms")
    return roon.build(env, connect=never, adapter=adapter)


# ------------------------------------------------------------------ arm (c)


def test_PAIRED_OFFERS_THE_TRANSPORT_AND_THE_TOKEN_IS_READ_PER_BUILD(tmp_path):
    """(c) Paired registers the family -- and the paired state is read LATE.

    The token file appears while the brain is already running: gx10-1 runs
    the pairing script and Ryan clicks Enable. A paired state decided once at
    startup would leave the robot mute until the next restart for a click
    that had already happened, so the family builder reads the token on every
    probe and this arm drives exactly that transition.
    """
    path = tmp_path / "token"
    env = IntegrationEnv({"ROON_CORE": "1.2.3.4", "ROON_TOKEN_FILE": str(path)})
    integration = build_absent_safe(env, adapter=FakeAdapter())

    assert [t.name for t in integration.families[roon.FAMILY]()] == ["roon_status"]

    roon.write_token(path, FIXTURE_TOKEN)
    names = [t.name for t in integration.families[roon.FAMILY]()]
    #: SEVEN since 287: `roon_browse` joined the six. The count is asserted
    #: rather than only the membership so a tool arriving or leaving is a red
    #: line here and not a silent change to what the robot is offered.
    assert "roon_play" in names and "roon_volume" in names and len(names) == 8, names
    assert "roon_browse" in names, names
    assert "roon_status" not in names, (
        "the status tool says transport is unavailable; offering it beside the "
        "transport would contradict seven working tools")


def test_THE_TOKEN_FILE_IS_WRITTEN_0600_AND_THE_MODE_IS_READ_BACK(tmp_path):
    path = tmp_path / "sub" / "token"
    roon.write_token(path, FIXTURE_TOKEN)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert roon.read_token(path) == FIXTURE_TOKEN
    assert roon.read_token(tmp_path / "nope") is None


def test_A_LOOSE_PARENT_IS_REFUSED_EVEN_THOUGH_THE_FILE_IS_600(tmp_path):
    """**A 600 FILE PROTECTS ITS CONTENTS AND NOT ITS IDENTITY.**

    `unlink` needs write on the DIRECTORY, not on the file, so a mode-600
    token in a group-writable directory can be removed and replaced by
    someone who cannot read it -- and the brain would load an attacker's
    token from a file whose own mode looks perfect. Asserting the file alone
    is an assertion about the weaker half (gx10-1, 2026-10-17).

    **THE EXPOSURE IS MASKED ON BOTH BOXES TODAY AND THIS ARM SAYS SO.**
    `~/.local/state/hexapod` is 775 on each, enclosed by a `~/.local/state`
    at 700, and the owning group has one member; so nothing can traverse to
    it but the owner. A risk claim carries its denominator the way a count
    does, and the honest statement is that this closes a hazard the
    enclosing permissions currently mask. It is kept because that masking is
    invisible to this code and changes without anyone noticing.
    """
    loose = tmp_path / "loose"
    loose.mkdir(mode=0o775)
    os.chmod(loose, 0o775)
    with pytest.raises(OSError) as e:
        roon.write_token(loose / "token", FIXTURE_TOKEN)
    assert "unlinked and replaced" in str(e.value)
    #: **AND NOTHING WAS WRITTEN, WHICH IS THE HALF THE FIRST VERSION OF THIS
    #: ARM MISSED.** It asserted the raise and stopped there, and the guard
    #: ran AFTER the write -- so driving the script by hand produced the
    #: right refusal with the token sitting in the directory the refusal was
    #: about. A post-condition that detects the hazard by creating it. The
    #: check moved before the open; this line is what would have caught it.
    assert list(loose.iterdir()) == [], (
        "the token was written and then refused: the guard is after the write")

    #: AND THE DIRECTORY THIS WRITER CREATES IS TIGHT BY CONSTRUCTION, so the
    #: script is correct run by somebody who never read any of this. `mkdir`
    #: applies the umask (0002 on these boxes), hence the explicit chmod.
    made = tmp_path / "fresh" / "roon"
    roon.write_token(made / "token", FIXTURE_TOKEN)
    assert stat.S_IMODE(made.stat().st_mode) == 0o700
    assert stat.S_IMODE((made / "token").stat().st_mode) == 0o600


def test_THE_CORE_IS_NOT_REQUIRED_ON_ARGV_AND_ITS_HOST_IS_NEVER_PRINTED(tmp_path):
    """**A PRIVATE LAN ADDRESS MUST NOT PASS THROUGH THE PROCESS TABLE.**

    `--core` was required with no default in the script's first version, and
    that is the opposite of what `--token-file` needs even though both are
    arguments. The token path is a DESTINATION whose choice belongs at the
    point of use, so a default would be this tree deciding where a secret
    lands. The core address is an INPUT with one canonical home the brain
    already reads, and requiring it on argv moves a private value out of a
    600 file into `/proc/<pid>/cmdline`, which is world-readable, for the
    whole 180 s of the wait (gx10-1, 2026-10-17, who also could not have
    supplied it: it does not read `integrations.env`, and the
    `integration.roon` row carries no address field its redaction passes).

    So the default is `ROON_CORE` through `load_integration_env` -- the
    tracked parser, not a retyped one -- and `--core` is an override.
    """
    import ast
    import subprocess
    import sys

    src = pathlib.Path(__file__).resolve().parents[2] / "tools" / "roon_pair.py"
    tree = ast.parse(src.read_text(encoding="utf-8"))
    args = {}
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call)
                and getattr(node.func, "attr", "") == "add_argument" and node.args):
            args[node.args[0].value] = {k.arg: k.value for k in node.keywords}

    assert args["--core"].get("required") is None, (
        "--core is required again: that puts the core address on argv")
    assert isinstance(args["--core"]["default"], ast.Constant)
    assert args["--core"]["default"].value is None
    #: AND THE TRACKED PARSER, not a second env reader written here.
    assert "load_integration_env" in src.read_text(encoding="utf-8")

    #: DRIVEN, not only read: the host must appear in no line of the output.
    out = subprocess.run(
        [sys.executable, str(src), "--core", "192.168.88.9:9330",
         "--token-file", str(tmp_path / "t"), "--dry-run"],
        capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert "192.168.88.9" not in out.stdout + out.stderr, (
        "the core's host reached the script's output, which lands in a transcript")
    assert "host redacted" in out.stdout and "port 9330" in out.stdout, (
        "the port and the fact an address was found must still print: a "
        "diagnosis needs both and neither is private")
    assert not (tmp_path / "t").exists()


def test_THE_PAIRING_SCRIPT_CHECKS_THE_PARENT_THE_SAME_WAY():
    """The two writers are deliberately the same shape, asserted by AST.

    A second spelling of this check is the two-spellings fault on the one
    piece of logic whose failure mode is loading somebody else's credential.
    """
    import ast

    src = pathlib.Path(__file__).resolve().parents[2] / "tools" / "roon_pair.py"
    tree = ast.parse(src.read_text(encoding="utf-8"))
    body = [n for n in tree.body
            if isinstance(n, ast.FunctionDef) and n.name == "save_token"]
    assert body, "save_token is gone from the pairing script"
    text = ast.unparse(body[0])
    assert "S_IWGRP" in text and "S_IWOTH" in text, (
        "the script writes a token without checking its parent directory")
    #: THE MODE IS ASSERTED AS A VALUE AND NOT AS A SPELLING. The first
    #: version of this line looked for the string "0o700" in `ast.unparse`'s
    #: output, and unparse renders an octal literal in DECIMAL (448), so the
    #: arm went red on a script that was correct. A text check over
    #: normalised source is a check on the normaliser.
    modes = {n.value for n in ast.walk(body[0])
             if isinstance(n, ast.Constant) and isinstance(n.value, int)}
    assert 0o700 in modes, "the script does not create its parent tight"
    assert 0o600 in modes, "the script does not write the token 600"


def test_A_BAD_VOLUME_CAP_FAILS_SHUT_TO_THE_DEFAULT():
    """A knob whose typo OPENS the guard is the `_flag` denylist fault."""
    for bad in ("", "lots", "0", "-5", "101"):
        env = IntegrationEnv({"ROON_CORE": "h", roon.VOLUME_CAP_KEY: bad})
        assert roon._volume_cap(env) == roon.VOLUME_CAP_DEFAULT, bad
    assert roon._volume_cap(IntegrationEnv({roon.VOLUME_CAP_KEY: "35"})) == 35


# ------------------------------------------------------------------ arm (d)


def test_THE_PRE_215_TREE_OFFERED_roon_status_ALONE(tmp_path):
    """(d) The reverse-apply arm, as a property rather than a revert.

    Before this task `build_family` was the only builder and `roon_status`
    said "transport control is not built yet". The transport now exists, so
    the thing to pin is that an unpaired core still lands exactly where the
    old tree did -- one read-only tool -- and that `roon_status`'s note no
    longer claims transport is unbuilt, because it is.
    """
    status = IntegrationStatus(name="roon")
    built = roon.build_family(status, "h:9330")
    assert [t.name for t in built] == ["roon_status"]
    note = asyncio.run(built[0].executor({}, None))["note"]
    assert "not built yet" not in note, (
        "the status tool still says transport is unbuilt; it is built and "
        "merely unpaired, and that is a different sentence")
    assert "Enable" in note and "Extensions" in note


# ------------------------------------------------------------------ arm (e)


def test_THE_TOKEN_REACHES_NO_ROW_NO_LOG_AND_NO_TOOL_ANSWER(tmp_path, caplog):
    """(e) The privacy pin, driven with a token that would be easy to leak.

    The token is a credential for Ryan's house. It is read to decide PAIRED
    and handed to the library, and it must appear in no status row, no tool
    answer and no log line -- the `brain.log`-carries-transcripts rule
    pointed at a secret.
    """
    import json
    import logging

    path = tmp_path / "token"
    roon.write_token(path, FIXTURE_TOKEN)
    env = IntegrationEnv({"ROON_CORE": "1.2.3.4", "ROON_TOKEN_FILE": str(path)})

    with caplog.at_level(logging.DEBUG):
        integration = build_absent_safe(env, adapter=FakeAdapter())
        built = integration.families[roon.FAMILY]()
        answers = [call(t, zone="Office", query="x", type="track",
                        action="pause", percent=10) for t in built]

    blob = json.dumps(answers) + json.dumps(integration.status.__dict__, default=str)
    blob += caplog.text + " ".join(t.description for t in built)
    assert FIXTURE_TOKEN not in blob, "the token escaped into an answer, a row or a log"
    #: AND NOT THE PATH EITHER IN THE LOG: a path is not a secret but it is a
    #: map to one, and the boot line is read by eye.
    assert str(path) not in caplog.text


def test_THE_SCROBBLERS_SOURCE_IS_LATE_BINDING_ON_THE_PAIRED_STATE(tmp_path):
    """Step 4: the stub retires, and `mind.roon_now_playing` HAD NO WRITER.

    `briefing_music.py:129` reads that attribute and nothing in any package
    set it, so `stub_now_playing` was not the documented default -- it was
    the only path, and retiring it meant creating the writer. This drives the
    source across the same unpaired-to-paired transition the family crosses.
    """
    path = tmp_path / "token"
    env = IntegrationEnv({"ROON_CORE": "1.2.3.4", "ROON_TOKEN_FILE": str(path),
                          roon.MUSIC_ZONE_KEY: "Office"})
    source = roon.now_playing_source(env, adapter=FakeAdapter())
    assert asyncio.run(source("Office")) is None, "unpaired must read as no reading"

    roon.write_token(path, FIXTURE_TOKEN)
    got = asyncio.run(source("Office"))
    assert got is not None and got["title"] == "Teardrop" and got["zone"] == "Office"
    #: THE SHAPE IS THE STUB'S, which is why `briefing_music` is untouched:
    #: `RoonNowPlaying` unwraps exactly these keys (step 1's census).
    assert set(got) == {"state", "title", "artist", "album", "zone"}


def test_NO_CORE_MEANS_NO_SOURCE_AT_ALL():
    assert roon.now_playing_source(IntegrationEnv({})) is None


def test_ZONE_ANY_TAKES_THE_FIRST_PLAYING_ZONE(tmp_path):
    path = tmp_path / "token"
    roon.write_token(path, FIXTURE_TOKEN)
    env = IntegrationEnv({"ROON_CORE": "1.2.3.4", "ROON_TOKEN_FILE": str(path),
                          roon.MUSIC_ZONE_KEY: roon.ZONE_ANY})
    got = asyncio.run(roon.now_playing_source(env, adapter=FakeAdapter())(roon.ZONE_ANY))
    assert got["zone"] == "Office", "the only `playing` zone in the fixture"


# ------------------------------------------------- the pairing script itself


def test_THE_PAIRING_SCRIPT_NAMES_NO_SECRET_LOCATION_AND_REQUIRES_THE_PATH():
    """**THE DESIGN DECISION, PINNED SO IT CANNOT REGRESS INTO A DEFAULT.**

    Brief 215 step 3 said the token lives under `~/.config/hexapod/`. On
    gx10-1 a write there is refused by that box's own permission settings,
    and naming a directory outside the guard would be guard shopping: a guard
    on secret-store writes exists so a HUMAN decides where secrets land. So
    the script names no location and the operator passes one.

    Asserted by AST over the argparse definition, not by a grep of the source:
    a grep passes on a line that mentions the flag and never defines it, and
    the thing being pinned is that `--token-file` has no default.
    """
    import ast

    src = pathlib.Path(__file__).resolve().parents[2] / "tools" / "roon_pair.py"
    tree = ast.parse(src.read_text(encoding="utf-8"))
    args = {}
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call)
                and getattr(node.func, "attr", "") == "add_argument"
                and node.args):
            kw = {k.arg: k.value for k in node.keywords}
            args[node.args[0].value] = kw

    assert "--token-file" in args, "the flag is gone"
    assert isinstance(args["--token-file"].get("required"), ast.Constant)
    assert args["--token-file"]["required"].value is True
    assert "default" not in args["--token-file"], (
        "--token-file grew a default; the operator chooses the path under "
        "their own permission settings, and this file chooses no location")
    #: **THIS ARM MAKES NO CLAIM ABOUT `--core` ANY MORE.** It asserted
    #: `--core` required=True, which was right when the two arguments were
    #: treated alike and became wrong the moment they stopped being --
    #: `test_THE_CORE_IS_NOT_REQUIRED_ON_ARGV_...` owns that property now and
    #: states the opposite for the opposite reason. An arm that pins two
    #: subjects reds for the wrong one.

    #: AND NO `~/.config` PATH ANYWHERE OUTSIDE THE PROSE. Every mention must
    #: be inside the module docstring, which is where the reason lives.
    #: The docstring is identified by POSITION (the module's first statement),
    #: not by comparing against `ast.get_docstring`, which cleans indentation
    #: and strips the trailing newline -- so an equality against it fails on
    #: whitespace and reads as a leak. Found by this arm going red on its own
    #: correct input.
    first = tree.body[0].value if (tree.body and isinstance(tree.body[0], ast.Expr)
                                   ) else None
    offenders = [
        node.value[:60] for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
        and ".config" in node.value and node is not first
    ]
    assert offenders == [], (
        f"a `.config` path outside the module docstring: {offenders}; this "
        "script must name no secret location")


def test_THE_FAKE_ADAPTER_CARRIES_EVERY_METHOD_THE_TOOLS_CALL():
    """**A DOUBLE THAT DRIFTS FROM ITS SUBJECT IS A GREEN SUITE OVER A DEAD
    PATH**, which is exactly how 221's defect lived: nothing compared the fake
    to the thing it stood for. Every public method on `RoonAdapter` is on this
    fake, so a method added there without a mirror here goes red instead of
    being quietly untested.
    """
    import inspect

    real = {n for n, _ in inspect.getmembers(roon.RoonAdapter, inspect.isfunction)
            if not n.startswith("_") and n != "connect"}
    mine = {n for n, _ in inspect.getmembers(FakeAdapter, inspect.isfunction)
            if not n.startswith("_")}
    assert real and real <= mine, ("the fake is missing", sorted(real - mine))


def test_EVERY_FAKE_PLAY_METHOD_CARRIES_THE_REAL_SIGNATURE():
    """**NAMES MATCHING IS NOT SIGNATURES MATCHING** (CLAUDE.md, 256: a
    two-positional store double let a `tool_call` row go unwritten for a
    month, its `TypeError` swallowed by a fail-open `except`).

    Every executor here wraps its adapter call in a blanket `except` that
    answers `{"ok": false}`, so a double one keyword behind the real method
    does not fail loudly -- it reports a polite refusal and the arm reads it
    as the tool working. `play_key` gained a keyword-only `marks` in 293's
    amendment and this file went red on exactly that shape, which is the
    only reason the fake was corrected rather than the kwarg dropped.
    """
    import inspect

    for name in ("search", "browse_path", "play_key", "play_music"):
        real = inspect.signature(getattr(roon.RoonAdapter, name))
        fake = inspect.signature(getattr(FakeAdapter, name))
        assert list(real.parameters) == list(fake.parameters), (name, real, fake)
        for arg, spec in real.parameters.items():
            assert fake.parameters[arg].kind == spec.kind, (name, arg)
