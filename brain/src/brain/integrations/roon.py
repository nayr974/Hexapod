"""Roon: a TCP reachability probe against the core, and `roon_status` only.

Task 12 Part D.2: "probe against a Roon core address knob (`ROON_CORE` in
integrations.env, absent → same stub path); family stubbed to `roon_status`
only." The transport control family is its own slice, and
`docs/rules/archive/tools-rrrobot-2026-09-06.md` section 6 says why the wrapper it replaces cannot
come across: RRRobot's `roon` tool is `bash {ws}/skills/roon/scripts/roon.sh <args>`
with a free-form argv (`wrappers.py:102-103`), which is exactly the shape T6
removes.

**Why TCP and not HTTP.** Roon's core speaks its own WebSocket protocol to
extensions on port 9330 and has no unauthenticated HTTP liveness endpoint; the
`roonapi` client RRRobot used needs a paired extension token to say anything at
all (`workspace-engines/skills/roon/scripts/roon_cli.py:36`, `81`). Pairing is
that later slice's problem. What this slice needs is the plan's word:
*reachability*. A TCP connect to the core's port answers it exactly -- the core
is on the LAN and listening, or it is not -- with no credential, no library and
no state.

`ROON_CORE` is `host` or `host:port`; the port defaults to 9330.

`roon_status` is a stub in the honest sense: it is a real tool that returns
what this integration actually knows (the core address, that it answered, when
that started) and says plainly that transport control is not here yet. It is
registered only while the core answers, so the model never sees it during an
outage -- which is the whole mechanism (`REWRITE-PLAN.md:494-498`), and the
sentence the Self block prints instead is the brief's own example.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import logging
import os
import pathlib
import re
import stat
import threading
import time
from collections import deque
from collections.abc import Mapping, Sequence
from typing import Any

from .. import row_keys as rk
from ..tools import Tool, ToolContext
from .base import PROBE_TIMEOUT_S, Integration, IntegrationStatus, ProbeOutcome, sanitize_error
from .secrets import IntegrationEnv

log = logging.getLogger("brain.integrations.roon")

NAME = "roon"
FAMILY = "roon"

#: The brief's own wording, and `REWRITE-PLAN.md:497-498`: "The model sees
#: 'music control unavailable' as a fact, not an error."
UNAVAILABLE_LINE = "Music control is unavailable: the Roon core is not answering."

#: Roon's extension broker port. The core also listens on 9100/9200 for its
#: own clients; 9330 is the one an extension dials, so it is the one whose
#: silence means "no extension will connect either".
DEFAULT_PORT = 9330


def split_core(value: str, *, default_port: int = DEFAULT_PORT) -> tuple[str, int]:
    """`host`, `host:port` or `roon://host:port` to `(host, port)`."""
    text = value.strip()
    if "://" in text:
        text = text.split("://", 1)[1]
    text = text.split("/", 1)[0]
    if text.startswith("["):  # a bare IPv6 literal, maybe with a port
        host, _, rest = text[1:].partition("]")
        port = rest.lstrip(":")
        return host, int(port) if port.isdigit() else default_port
    host, _, port = text.rpartition(":")
    if not host or not port.isdigit():
        return text, default_port
    return host, int(port)


class RoonProbe:
    """One TCP connect to the core, with a timeout, and nothing else."""

    def __init__(self, host: str, port: int = DEFAULT_PORT,
                 *, timeout_s: float = PROBE_TIMEOUT_S, connect: Any = None) -> None:
        self.host = host
        self.port = port
        self.timeout_s = timeout_s
        #: The test seam: a callable with `asyncio.open_connection`'s signature.
        self._connect = connect or asyncio.open_connection

    @property
    def address(self) -> str:
        return f"{self.host}:{self.port}"

    async def __call__(self) -> ProbeOutcome:
        try:
            reader, writer = await asyncio.wait_for(
                self._connect(self.host, self.port), self.timeout_s
            )
        except TimeoutError:
            return ProbeOutcome.down(
                f"no answer from {self.address} in {self.timeout_s:g} s",
                detail=f"{self.address} did not answer",
            )
        except (OSError, asyncio.CancelledError) as exc:
            if isinstance(exc, asyncio.CancelledError):
                raise
            return ProbeOutcome.down(
                f"{type(exc).__name__}: {exc}", detail=f"{self.address} is unreachable"
            )
        try:
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()
        except Exception:  # noqa: BLE001 - closing a probe socket is not news
            log.debug("roon: closing the probe socket failed", exc_info=True)
        del reader
        return ProbeOutcome.reachable(f"{self.address} answered")


# ---------------------------------------------------- what is playing (18 D)

#: `docs/rules/mind-faculties.md` s22: the scrobbler's zone knob, "`MUSIC_ZONE`
#: default Office (`any` = first playing zone)". It lives in the same
#: `integrations.env` as `ROON_CORE`, beside the address it needs.
MUSIC_ZONE_KEY = "MUSIC_ZONE"
ZONE_DEFAULT = "Office"
#: **HIS ZONES, READ OFF THE TOOL'S OWN ANSWER AND NOT TYPED** (293 step 3).
#: `roon_zones` row 1028 at 2026-10-26T05:58:28.715Z, quoted in results 290
#: section 1.6: `Office` stopped, `Bedroom` paused, `Living Room` paused,
#: `HD800` stopped. That is the core answering, through the robot's own tool,
#: and it is the only reading of his zone set this repository holds.
#:
#: **DECLARED HERE SO THE PROMPT AND THE CODE HAVE ONE OWNER.** The names go
#: into `prompts/TOOLS.md` so the model need not spend a call learning them,
#: and `tests/rules/test_roon_music_skill.py` asserts the two agree; a prompt
#: that quietly drifts from the measurement is a second speller.
#:
#: **IT IS A READING WITH A DATE, NOT A FIXTURE.** A renamed zone makes this
#: stale, and the prompt says so and sends the model to `roon_zones`;
#: `resolve_zone` already refuses an unknown name with the live candidates
#: named, so the stale case costs a legible refusal and never a wrong room.
ZONES_OBSERVED = ("Office", "Bedroom", "Living Room", "HD800")
#: **AND THE PER-ZONE VOLUME DEFAULTS BRIEF 293 ASKS FOR ARE ABSENT.** Not
#: zero and not "the same everywhere": no reading in `docs/results/` or
#: `bench/` carries a volume for any zone, `roon_volume` has never been
#: called (results 290 section 1.4 counts the family: `roon_transport` 1 row,
#: `roon_volume` none at all), and `VOLUME_CAP_DEFAULT` is a ceiling we chose,
#: not a level he set. Writing one in would be inventing his taste, so the
#: prompt carries the cap and no defaults, and the reading is owed.
VOLUME_DEFAULTS_OBSERVED: dict[str, int] = {}
ZONE_ANY = "any"

#: s22: "subprocess timeout 30 s". There is no subprocess here; this is the cap
#: on whatever reader the transport slice supplies.
NOW_TIMEOUT_S = 30.0

#: Why the stub reader answers nothing. The same sentence `roon_status` prints,
#: for the same reason: an absence stated plainly beats a clean failure
#: (`docs/rules/archive/tools-rrrobot-2026-09-06.md` s6, commit `0171643`).
NOT_BUILT = "transport control is not built yet"


async def stub_now_playing(zone: str) -> dict[str, Any] | None:
    """The reader the port ships with: none, and it says so.

    Task 12 Part D.2 stubbed this integration's family to `roon_status` only,
    and pairing an extension (the only way to ask a core what is playing --
    `roon_cli.py:36,81`) is the transport slice's problem. Until then the
    scrobbler's source is this: `None`, which its caller records as
    "skipped, no transport", never as a failure and never as silence.
    """
    del zone
    return None


class RoonNowPlaying:
    """One reading of a zone, with a timeout and a reason for every refusal.

    The seam is `source`: a coroutine taking the zone name and returning what
    `roon.sh now <zone> --json` returned (`{state, title, artist, album,
    zone}`) or `None`. The tests pass a stub core; the shipped default is
    `stub_now_playing`, so nothing in this process ever opens a Roon socket
    that this slice did not build.

    Reachability is **not** asked here. It is `state.integration.roon`, written
    by `IntegrationRunner`, and the job that owns the scrobble consults that row
    before it calls this at all (`REWRITE-PLAN.md:705-707`, D11). Keeping the
    two apart is what lets the job record "skipped, unreachable" without a
    socket, which is the whole correction.
    """

    def __init__(self, zone: str = ZONE_DEFAULT, *, source: Any = None,
                 timeout_s: float = NOW_TIMEOUT_S) -> None:
        self.zone = zone or ZONE_DEFAULT
        self.timeout_s = timeout_s
        self._source = source or stub_now_playing

    @property
    def stubbed(self) -> bool:
        return self._source is stub_now_playing

    async def __call__(self) -> dict[str, Any]:
        """`{ok, reason, track}`. Never raises, never blocks past the cap."""
        try:
            reading = await asyncio.wait_for(self._source(self.zone), self.timeout_s)
        except TimeoutError:
            return {"ok": False, "reason": f"no answer in {self.timeout_s:g} s",
                    "track": None}
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - s22: "any error -> None"
            return {"ok": False,
                    "reason": sanitize_error(f"{type(exc).__name__}: {exc}"),
                    "track": None}
        if not isinstance(reading, Mapping):
            return {"ok": False, "reason": NOT_BUILT if self.stubbed else "no reading",
                    "track": None}
        return {"ok": True, "reason": "", "track": dict(reading)}


def now_playing(env: IntegrationEnv | None = None, *, source: Any = None,
                timeout_s: float = NOW_TIMEOUT_S) -> RoonNowPlaying:
    """The reader for the zone `MUSIC_ZONE` names, defaulting to Office."""
    zone = (env.get(MUSIC_ZONE_KEY) if env is not None else None) or ZONE_DEFAULT
    return RoonNowPlaying(zone, source=source, timeout_s=timeout_s)


# ------------------------------------------------- task 215: the transport
#
# T6's rule throughout: every tool below has a CLOSED schema. RRRobot's `roon`
# tool was `bash .../roon.sh <args>` with a free-form argv
# (`wrappers.py:102-103`), which is the shape this port exists to remove.

#: **THE TOKEN'S PATH IS A KNOB WITH NO DEFAULT, AND THAT IS A DECISION.**
#: Brief 215 step 3 said the token "lives in its own 600 file under
#: `~/.config/hexapod/` (the worker names the path)". It does not, and the
#: reason is not convenience: on gx10-1 a write under `~/.config/hexapod/` is
#: refused by that box's own permission settings as a secret-store write, and
#: `tools/roon_pair.py` is a script THIS box hands THAT box to run.
#:
#: The tempting repair -- name a directory outside the guard -- is guard
#: shopping: a guard on secret-store writes exists so a HUMAN decides where
#: secrets land, and picking a path that clears its letter while defeating its
#: purpose is not ours to do (gx10-1 proposed it, withdrew it, and the
#: exchange is in results 215). So this file names no location at all. The
#: pairing script takes the path as a required argument under the operator's
#: own settings, and the brain reads it from this knob, which Ryan maintains
#: in the same `integrations.env` as `ROON_CORE`.
#:
#: Hand-placing the token was the other route and is worse on its own merits,
#: independent of any record: the token is MINTED by the pairing flow, so for
#: a human to place it the script must PRINT it, which puts a live credential
#: in a transcript. That is 2026-09-20's key rotation in a new costume.
TOKEN_FILE_KEY = "ROON_TOKEN_FILE"

#: The extension's own identity, as Roon shows it in Settings -> Extensions.
#: Ryan clicks Enable on this name, so it is the robot's and not a library
#: default.
EXTENSION_INFO = {
    "extension_id": "ca.ctrlaltdelight.hexapod",
    "display_name": "Hexapod",
    "display_version": "1.0.0",
    "publisher": "ctrlaltdelight",
    "email": "ryan@ctrlaltdelight.ca",
}

#: **THE VOLUME CAP, AND WHY 70 AND NOT 100.** `roon_volume` takes an ABSOLUTE
#: percent, so a model that misreads a request can put a zone to full in one
#: call, and the robot shares a house. 70 is chosen as the highest value that
#: is still unmistakably "loud music" rather than "an emergency", so the cap
#: never gets in the way of a normal request and does bound the bad one. It is
#: a knob because the right number is Ryan's room and not this file's opinion;
#: the default is the conservative end, which is the direction a cap should
#: fail. There is no relative form in this slice, so no sequence of small
#: steps can walk past the cap either.
VOLUME_CAP_KEY = "ROON_VOLUME_CAP"
VOLUME_CAP_DEFAULT = 70
#: **BRIEF 929: THE ROBOT'S OWN CEILING, HIS NUMBER** ("Default volume at 10,
#: I can turn it up if I want to"; "plays with a volume of 10 when it does,
#: never higher"). A `roon_volume` call that is NOT his own turn's -- an
#: activity, an inner-life pass, an unprompted run, any caller that names no
#: turn of his (`his_turn`) -- is refused above this, here at the tool's
#: boundary, so no path of the robot's own can raise a zone past it. His turn
#: is held only by `VOLUME_CAP_KEY`, as before.
OWN_VOLUME_CAP = 10
#: **BRIEF 929, PLANNING'S RULING: THE ONE EXEMPTION, GIVING HIS LEVEL BACK.**
#: When the robot's own start brings a louder zone DOWN to 10 it records what
#: it found in this state row (`{"zone", "found", "set", "at"}`, written by
#: `activities._start_music`, never by the caller of the restore). An own call
#: above 10 passes this boundary only as that restore: the zone the record
#: names, never above `found`, never while the zone is playing, and once
#: (`restored_at` is stamped on the record). It writes its own ledger row.
LEVEL_FOUND_STATE = "music.level_found"
RESTORE_EVENT = "restore"

#: The transport verbs, as DATA and not as a branch, so the schema's enum and
#: the executor's dispatch cannot drift apart (the `ADDRESSED_SUPPRESSING`
#: lesson: a one-way rule built as data cannot be contradicted by a branch).
TRANSPORT_ACTIONS = ("pause", "resume", "stop", "next", "previous")
SEARCH_TYPES = ("track", "album", "artist", "playlist")
#: TASK 221. Roon's search hierarchy answers with CATEGORY HEADINGS and the
#: results sit one level inside the one you want. The titles are the CORE's
#: words, read from Roon's browse API and not from us, so a mismatch is
#: reported with what the core did offer rather than swallowed as "no matches".
#:
#: **256 STEP 3b: THESE FOUR TITLES ARE STILL UNOBSERVED AND ARE LEFT ALONE.**
#: Results 256's reading found no successful search page anywhere in the
#: record -- 6 of 6 post-221 calls never reached a category list at all -- so
#: the core has never once told us what it calls these headings. They are
#: neither confirmed nor refuted, and changing them now would be guessing in
#: the direction of whichever guess felt better. What 3b fixes instead is the
#: REPORTING: until now "we asked for a heading the core does not have" and
#: "the core said there were no matches" were one refusal, so Ryan heard that
#: searching was broken when at least half the time his library simply had
#: nothing.
#:
#: **286 STEP 1 (2026-10-26): THREE OF THE FOUR ARE NOW THE CORE'S OWN WORDS
#: AND NOTHING HERE CHANGED.** gx10-1's probe browsed hierarchy `search` with
#: `input: "Ninajirachi"` against Ryan's live core and read a six-item page
#: (results 286 section 1.6): `Ninajirachi` (2 Albums), `Artists`, `Albums`,
#: `Composers`, `Tracks`, `Works`. `Tracks`, `Albums` and `Artists` match
#: letter for letter, so the guess was right and the values stand unedited.
SEARCH_CATEGORY = {"track": "Tracks", "album": "Albums",
                   "artist": "Artists", "playlist": "Playlists"}
#: **WHICH OF THEM THE CORE HAS ACTUALLY SAID, AND IT IS A DISCRIMINATOR AND
#: NOT A DECORATION** (286 step 2, from results 286 sections 1.6 and 1.7).
#:
#: The page above lists only categories that HAVE hits -- every heading on it
#: carried a non-zero count in its subtitle and not one carried a zero -- so a
#: heading's ABSENCE means "nothing in that category matched", not "we spell it
#: wrong". For a title the core has said to us, those two readings are no
#: longer tied: `Albums` missing from a page that answered is his library
#: having no matching album, which is `no_results` and not a fault. For a title
#: it has never said -- `Playlists`, which no measured page has carried -- the
#: two are still tied and `heading_missing` is the honest answer, because the
#: one query measured cannot tell them apart and the discriminator is a search
#: whose results DO include a playlist. Adding a title here is a MEASUREMENT:
#: it says the core printed that word on a page we read.
SEARCH_CATEGORY_OBSERVED = frozenset({"Tracks", "Albums", "Artists"})
#: **THE ONE CORE TITLE THE RECORD DOES CONTAIN**, unlike the four above:
#: `No Results` came back in 3 of 6 post-221 calls at ~101 ms, which is the
#: core answering promptly that it found nothing. Matched case-insensitively
#: like every other heading, and it is a HEADING the core offers rather than
#: an error it raises -- which is exactly why it was invisible before: it
#: arrived as "a category list without a `Tracks` heading in it".
SEARCH_NO_RESULTS_TITLE = "no results"
SEARCH_HIERARCHY = "search"
#: The hierarchies a key may name. A key is `<hierarchy>:<item_key>` because an
#: `item_key` is scoped to the hierarchy that issued it, and a bare key would
#: let a search result be replayed under `browse`, where it may or may not mean
#: the same thing -- see `play_key`.
BROWSE_HIERARCHIES = frozenset({"search", "browse"})
#: **THE KEY'S LIFETIME, NAMED** (brief 221 step 1). A browse `item_key` is
#: issued inside a SESSION and means nothing outside it: the next search in the
#: same session sends `pop_all` and resets the stack, after which the same
#: `item_key` may address a different item. So a key carries the GENERATION of
#: the search that issued it, and the adapter refuses a key from an earlier
#: generation instead of browsing it.
#:
#: **A STALE KEY IS A COUNTED REFUSAL AND NEVER A DIFFERENT ITEM.** That is the
#: whole reason the generation is in the key rather than tracked loosely: the
#: failure we must not have is music starting that nobody asked for, which is
#: what browsing a recycled key can do. The lifetime is "until the next search
#: in the same zone, or until the brain restarts", and both ends are refusals
#: and not surprises.
#:
#: The session is per ZONE (`multi_session_key`), so a search in the kitchen
#: does not invalidate one in the office.
STALE_KEY_REASON = "stale_key"
#: `roonapi.roonapi.PAGE_SIZE`, read from the installed package and spelled
#: here rather than imported: a private module constant is not an API, and the
#: value is a page size we choose for our own calls.
BROWSE_PAGE = 100
SEARCH_LIMIT_DEFAULT = 5
SEARCH_LIMIT_MAX = 20

#: ==========================================================================
#: TASK 287: A SEARCH THE CORE IS STILL ANSWERING IS NOT A FAILURE.
#: ==========================================================================
#:
#: **THE MEASUREMENT THIS NUMBER COMES FROM, AND IT IS NOT A ROUND GUESS.**
#: `roonapi` 0.1.6's `_request` polls 50 x 0.05 s = 2.5 s and then returns
#: `None` (`roonapi/roonapi.py` `_request`, installed package; it also
#: `del`etes the pending entry, so the abandoned answer is DISCARDED and a
#: second reading is a second REQUEST, never a longer wait on the first). The
#: poll is not an argument at the call site.
#:
#: gx10-1 measured, against Ryan's live core (results 286 sections 1.8 and
#: 3.6): a first `input` browse abandoned at **2,509.1 ms**, another answering
#: at **1,458.8 ms**, and the same search warm at **352.2 ms**; through the
#: live tool path, one `artist` ask at 2,628 ms answering `no_results` (one
#: abandoned poll plus a ~119 ms load) and the SAME query 3 min 46 s later
#: answering `ok` at 1,711 ms, with a later replicate at 5,032 and 5,018 ms
#: (two polls each). So the first reading of a cold search loses to the poll
#: about half the time and the second reading, with the search warm in the
#: core, is inside it.
#:
#: **TWO READINGS AND NOT THREE**, which is the planning session's ceiling
#: (brief 287): 2 x 2.5 s = 5.0 s per library call, which is what the three
#: `timeout` rows in the record already cost Ryan, so the ceiling buys the
#: recovery without making the worst case worse than it is today.
BROWSE_ATTEMPTS = 2
#: The library's own poll, spelled here because the ceiling below is derived
#: from it and a reader must be able to check the arithmetic. Not imported:
#: it is a local in `_request`, not an API.
BROWSE_POLL_S = 2.5
BROWSE_CEILING_S = BROWSE_ATTEMPTS * BROWSE_POLL_S

#: **THREE STATES, AND THEY WERE ONE.** A `None` from the library is the
#: READER giving up, not the core answering; folding it into "no results" is
#: the fault family that has cost this repository a red receipt more than
#: once (256 step 3b, 286 section 1.4). With one retry there are three
#: readings of a browse and they want three different answers from the robot:
#:
#:   `answered`   the core replied inside the first poll. Nothing to say.
#:   `retried`    it did not, we asked AGAIN, and the second reading answered.
#:                THE CORE WAS STILL WORKING. The result is good and the row
#:                says the ceiling was approached.
#:   `abandoned`  both readings expired. We stopped listening; this is
#:                `BrowseTimeoutError` and `timeout`, exactly as today.
#:
#: None of the three is "the core said nothing matched" -- that is an ANSWERED
#: page, and it is `NoResultsError`. Four readings, four answers, and the
#: instrument proves it saw something before any of them is believed.
BROWSE_ANSWERED = "answered"
BROWSE_RETRIED = "retried"
BROWSE_ABANDONED = "abandoned"
BROWSE_STATES = (BROWSE_ANSWERED, BROWSE_RETRIED, BROWSE_ABANDONED)

#: What a tool answer carries so a census can count the ceiling. The boolean
#: is `brain/row_keys.py`'s constant and not a second spelling of it: the
#: registry writes that same name onto every `tool_call` row.
BROWSE_RETRIED_KEY = rk.TOOL_CALL_BROWSE_RETRIED
BROWSE_STATE_KEY = "browse_state"
BROWSE_CALLS_KEY = "browse_calls"
BROWSE_MS_KEY = "browse_ms"
#: **293 PART 3: THE PAGE A REFUSAL STOPPED ON, WHOLE, AND NOT THE STRING THE
#: MODEL READS.** `_refusal` puts the page in `error` and `sanitize_error` cuts
#: that at `base.ERROR_CHARS` (200), measured: a nine-action level is 284
#: characters of page and arrives as 199 characters ending in an ellipsis. So
#: the evidence and the sentence are now two different objects on the same row
#: -- the sentence is for the model, this key is for whoever has to read the
#: level afterwards, and it is a LIST of `{title, hint}` rather than prose
#: because the thing a later reader needs is the page, not a description of
#: it. Bounded only by the load's own `count` (`BROWSE_PAGE`, 100).
OFFERED_KEY = "offered"
#: **WHAT THE KEY WALK ACTUALLY FIRED, BY TITLE.** `play_key` answers a bare
#: `True` and `roon_play`'s row records `{ok, zone, played}`, so an album
#: that played on 2026-10-29 (row 1190, `Harvest`) left no trace of which
#: action did it and its action titles are still unrecorded for that reason
#: (293's correction of 04:28Z). `play_music` returns its own `action`; this
#: is the same fact for the path that cannot, and it is what lets the reply
#: say "shuffling <artist>" rather than "playing" when the page offered no
#: `Play Now`. `None` on every call that fired nothing.
ACTION_FIRED_KEY = "action_fired"
#: The core's OWN count for the level `offered` was read from, so a bounded
#: page cannot be mistaken for a whole one. Results 293's 11.5 part asks for
#: it by name beside `offered`: the only complete reading of row 1188's page
#: in the record came from `roon_browse`'s `count 20`, not from the refusal
#: built to capture it.
OFFERED_COUNT_KEY = "offered_count"

#: The hierarchy `roon_browse` and `play_media` walk, as against `search`'s.
BROWSE_HIERARCHY = "browse"
#: A level `roon_browse` lists: 20 rows by default, one page at most, because
#: a second page is a second `browse_load` and the count beside the rows is
#: what tells the model there are more.
BROWSE_LIST_DEFAULT = 20
BROWSE_LIST_MAX = BROWSE_PAGE
#: How many titles a "that level has no such thing" refusal names. The
#: evidence has to be readable: a level with 4,000 artists would otherwise
#: put 4,000 of Ryan's titles in one error string.
BROWSE_OFFERED_MAX = 20
#: **THE TWO HINTS A READ-ONLY WALK MUST NEVER BROWSE.** Browsing an `action`
#: IS the play -- it is the last step `play_key` takes -- and an `action_list`
#: is one level above it. `roon_browse` refuses both rather than entering
#: them, which is what makes "read-only" a property of the code and not of the
#: tool's description.
PLAYING_HINTS = frozenset({"action", "action_list"})

#: ==========================================================================
#: TASKS 290 STEP 3 AND 293: ONE CALL FROM A QUERY TO A PLAYING TRACK.
#: ==========================================================================
#:
#: **THE LEVEL SHAPE IS MEASURED, NOT DESIGNED** (results 290 section 2.7,
#: gx10-1's `probe_play_walk.py` against Ryan's own core, three runs agreeing
#: item for item). From a search page, entering a category heading gives the
#: results; entering a RESULT gives a one-item level that REPEATS the item
#: just entered rather than showing its contents; entering THAT gives the
#: actions. So for a track the actions sit at level 3 and carry the titles
#: `Play Now`, `Add Next`, `Queue`, `Start Radio`, all hint `action`.
#:
#: **THE ONE SHAPE THE RECORD DOES NOT HOLD IS THE ALBUM'S** (results 290
#: sections 2.8 and 2.10; 290 step 4's probe stopped at the extension
#: approval, so it is still absent on 2026-10-29). An album's repeated item
#: is still hint `list` after two descents, so what an album offers below
#: that is ABSENT -- not empty, not zero: the core was never asked. The walk
#: below therefore does not guess it. It descends while the core keeps
#: handing back the SAME item, or into the ONE item a level hints
#: `action_list` (293's album leg: row 1188's `Play Artist` sat among 19
#: `list` siblings, and row 1190 reached an album's actions through that
#: shape), and refuses with `action_missing` naming every title and hint the
#: level did offer the moment the page is neither. **And the level is the
#: instrument either way**: since 293's correction of 04:28Z the titles ride
#: `offered` on the play as well as on the refusal, so the first real
#: album ask records what an album offers whether it starts or not -- which
#: is what 2.10 asks a further probe run for, taken on the robot instead.
ACTION_PLAY_NOW = "Play Now"
#: The action titles read off Ryan's core at level 3 (results 290 section
#: 2.7, all four hint `action`). Declared so the tool's schema offers the
#: core's own words rather than ours, and MATCHED BY TITLE and never by
#: position: `Play Now` was at index 0 in all three runs, so a position would
#: work today, and a position that happens to be right is the fault 221 took
#: out of the zone pick.
ACTION_TITLES_OBSERVED = (ACTION_PLAY_NOW, "Add Next", "Queue", "Start Radio")
#: **AN ARTIST'S PAGE IS NOT A TRACK'S, AND THIS IS MEASURED TOO.** Row 1187
#: (Ryan's own turn r2807ffffddba, `type: artist`, query "something good";
#: gx10-1's read, results 293's 11.1-11.13 parts, 2026-10-29) came back with
#: `Shuffle` and `Start Radio` and NO `Play Now` -- a real absence, not a cut
#: page: the whole refusal was 129 characters against a 200-character limit.
ACTION_SHUFFLE = "Shuffle"
#: **WHAT "PLAY THIS" IS CALLED ON THE KEY PATH, IN ORDER, AND THE LIST IS
#: SHORT ON PURPOSE.** `roon_play` is handed a key for a thing Ryan has been
#: shown and has picked, with no `action` argument to say what to do with
#: it, so the tool has to know which titles MEAN "play it now". `Play Now`
#: does. `Shuffle` does there, for the pages that offer nothing else (293's
#: correction of 2026-10-29 04:28Z). **BRIEF 658 (decision 258) TOOK THAT
#: READING OFF THE ONE-CALL PATH**: "I want it to play an album by default,
#: not shuffle unless directly asked". Shuffling is no longer how an artist
#: plays: `roon_play_music` asked for an artist goes to one of the artist's
#: albums and fires that album's `Play Now`, shuffles only on `shuffle: true`
#: (his words said shuffle or mix), and never falls back to `Shuffle`: an
#: artist with no album anywhere Roon lists one is refused `no_album` before
#: anything starts, so the robot asks him (brief 856).
#:
#: `Start Radio`, `Queue` and `Add Next` are NEVER chosen unasked. Each of
#: them answers a different question from the one he asked, and a tool that
#: reaches for the next plausible title when the one it wants is absent is
#: guessing -- which is what choosing by POSITION was doing silently.
PLAY_ACTION_PREFERENCE = (ACTION_PLAY_NOW, ACTION_SHUFFLE)
#: **WHAT THE ROBOT SAYS IT DID, KEYED BY THE TITLE THE CORE OFFERED.**
#: 293's correction of 2026-10-29 04:28Z asks for the artist leg with "the
#: reply saying so" -- a `Shuffle` (since brief 658, only when he asked for
#: one) must not be reported as `Play Now`, the
#: half of Ryan's 2026-10-29 turn that
#: WAS a fault of ours to fix ("it kept offering me shuffle instead of just
#: playing it" was the model's own reading of a refusal, and the tool gave
#: it no word for the action it did fire). The verb is DATA here rather than
#: a sentence in the prompt because the choice is the tool's: the prompt
#: cannot know which title the page offered, and a model left to phrase it
#: from `action: "Shuffle"` is the same guess one level up.
ACTION_SAID = {ACTION_PLAY_NOW: "playing", ACTION_SHUFFLE: "shuffling",
               "Add Next": "queued next", "Queue": "queued",
               "Start Radio": "starting radio for"}
#: ==========================================================================
#: BRIEF 658 (decision 258): ASKED FOR AN ARTIST, IT PLAYS AN ALBUM.
#: ==========================================================================
#:
#: The artist's own page is the measured one (results 293's 11.4a part, row
#: 1188/1189, Ryan's `Neil Young`): `Play Artist` (hint `action_list`, whose
#: actions are `Shuffle` and `Start Radio` -- rows 1187 and 6062/6064) among
#: the artist's albums, every one hint `list`, in the core's own order. An
#: album's page is entered through its `Play Album` action list (row 1190
#: played `Harvest` through it), whose `Play Now` plays from track one.
ARTIST_ENTRY_TITLE = "Play Artist"
ALBUM_ENTRY_TITLE = "Play Album"
#: The play tool's argument: True only when his words said shuffle or mix.
SHUFFLE_ARG = "shuffle"
#: The answer's keys for the album leg: which album, whose, and why that one.
ALBUM_KEY = "album"
ARTIST_KEY = "artist"
CHOSEN_BY_KEY = "chosen_by"
#: Why the answer is not the default.
WHY_KEY = "why"
#: `chosen_by`: one he has played before (most played, tie to most recent),
#: else the first main album as Roon lists them, else the first album at all.
CHOSEN_PLAYED = "played_before"
CHOSEN_MAIN = "main_album"
CHOSEN_FIRST = "first_listed"
#: **WHERE THE PAGE TELLS THEM APART.** Roon's artist page carries a title
#: and a subtitle per album and no release-type field, so a single, an EP, a
#: compilation or a live record is told apart only by what those two say.
NOT_A_MAIN_ALBUM = re.compile(
    r"\bsingles?\b|\b(?:ep|e\.p\.)\b|\bcompilations?\b|\bgreatest hits\b"
    r"|\bbest of\b|\banthology\b|\bthe essential\b|[(\[]\s*live\b|\blive\s*[)\]]"
    r"|^live\b|\blive (?:at|in|from|on)\b|\(live\)", re.IGNORECASE)
#: The key that carries it on `play_music`'s answer, beside `action`: the
#: title is for the record and the row, this is for his ears.
SAY_KEY = "say"
#: ==========================================================================
#: BRIEF 856: AN ARTIST'S ALBUMS, WHEREVER ROON LISTS THEM.
#: ==========================================================================
#:
#: His words (12-06): "the robot still hasn't been able to play an album and
#: still keeps shuffling music". The record (tool_calls 12058 `The Distillers`
#: and 14706 `Kruder & Dorfmeister`, both "0 Albums"): the search's `Artists`
#: hit for an artist whose records are NOT in his library is the streaming
#: service's artist -- absent from `Library > Artists` (rows 14248, 14259) --
#: and entering it gives the one-item repeat whose entry is only `Shuffle` and
#: `Start Radio`. That artist's albums are never under the artist in the
#: search hierarchy: they sit in the search's own `Albums` category, the
#: library's with a plain artist subtitle and the service's with Roon's link
#: markup `[[id|Name]]` (rows 1367, 1399, 3652). So the walk reads the
#: artist's page (every page of it, against the core's count), enters a
#: heading level when the page holds headings instead of albums, and failing
#: both searches `Albums` for the artist: library first, then the service.
#: An artist none of those finds is refused `no_album` and NOTHING starts.
FOUND_IN_KEY = "found_in"
FOUND_ARTIST_PAGE = "artist_page"
FOUND_LIBRARY = "library"
FOUND_SERVICE = "service"
#: Roon's link markup in a search subtitle: `[[460666|Queens of the Stone Age]]`.
ROON_LINK = re.compile(r"\[\[\d+\|([^\]]*)\]\]")
#: Several artists in one subtitle ("Brody Dalle, The Distillers").
ARTIST_SPLIT = re.compile(r"\s*(?:,|;|\s/\s)\s*")
#: How many of the search's `Albums` rows are read for the artist's own.
ALBUM_SEARCH_LIMIT = SEARCH_LIMIT_MAX
#: A heading on an artist's page that is entered LAST, not first: what he
#: did not ask for when he named the artist (appearances, singles, live).
#: Order only -- a page whose only heading is one of these is still entered.
HEADING_PASSED_OVER = re.compile(
    r"appear|single|\bep\b|compilation|\blive\b|video|playlist", re.IGNORECASE)
#: **THE DESCENT BOUND, DERIVED FROM THE RECORD AND NOT CHOSEN.** From the
#: search result item: 2 descents reach a TRACK's actions (the repeat, then
#: the actions -- results 290 section 2.7, measured three times). Results
#: 290 section 2.10 enumerates exactly two further levels an ALBUM may need
#: before its actions appear (its points 1 and 2, "level 3" and "level 4"),
#: and no measurement says there are more. 2 + 2 = 4, and a core that wants
#: a fifth gets `action_missing` with its page on the row rather than an
#: unbounded walk -- which is how the missing measurement arrives.
PLAY_DESCENT_MAX = 4

#: **THREE STATES FOR THE ONE CALL THAT IS NOT A READ**, and they were two.
#: `play_key` ended `api.browse_browse({...}); return True` -- the action's
#: answer discarded -- so "the core took it" and "we stopped listening" were
#: one `ok: true`. An ambiguous play is worse than a slow one: the robot
#: cannot tell whether to try again, and trying again is a second play.
#:
#:   `confirmed`    the core answered the action browse. It took it.
#:   `unconfirmed`  the poll expired. The core MAY have played. This is NOT
#:                  `ok` and NOT a plain `timeout`, because a timeout on a
#:                  read costs nothing and this one may have started music.
#:
#: There is no third value here because there is no third thing the call can
#: do; the third state of the SURFACE is "no action was ever fired", which is
#: every other refusal below and is why they are separate slugs.
ACTION_CONFIRMED = "confirmed"
ACTION_UNCONFIRMED = "unconfirmed"
ACTION_STATES = (ACTION_CONFIRMED, ACTION_UNCONFIRMED)
#: **THE LATCH, WHICH IS WHAT "DESIGN FOR THE DISTINCTION" MEANS HERE.** An
#: unconfirmed action arms the zone: the next play into that zone is REFUSED
#: until something reads what the zone is doing. The discriminator is
#: `roon_now_playing`, which is a read of the client's zone subscription and
#: costs no browse, and calling it clears the latch. The subscription can lag
#: the core, so the latch does not claim to answer the question -- it stops
#: the robot answering it by guessing, and the refusal's words send the
#: question to the person in the room, whose ears are the ground truth.
UNCONFIRMED_LINE = ("that was sent and the core did not answer -- it may be "
                    "playing already; check before sending it again")

#: The third status, beside reachable and unreachable. The core answers and
#: the extension is not enabled, which is neither "working" nor "down" and
#: reads as a fault if it has to be one of the two.
UNPAIRED_LINE = ("Music control is waiting for the Roon extension to be "
                 "enabled in Roon, Settings, Extensions.")
UNPAIRED_DETAIL = "the core answers; the extension is not enabled in Roon"


def token_path(env: IntegrationEnv | None) -> pathlib.Path | None:
    """Where the token lives, or None if nobody has said. Never a default."""
    raw = (env.get(TOKEN_FILE_KEY) if env is not None else None) or ""
    text = str(raw).strip()
    return pathlib.Path(text).expanduser() if text else None


def read_token(path: pathlib.Path | None) -> str | None:
    """The token, or None. **NEVER LOGGED, NEVER RETURNED IN A ROW.**

    Every caller here uses it only to decide PAIRED or not, or hands it
    straight to the library. A reader that wanted to print it would have to
    write that line itself, which is the point of keeping this the one door.
    """
    if path is None:
        return None
    try:
        text = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return text or None


def _assert_parent_tight(path: pathlib.Path) -> None:
    """Refuse a parent directory anyone but the owner can write.

    **A 600 FILE PROTECTS ITS CONTENTS AND NOT ITS IDENTITY.** `unlink` needs
    write on the DIRECTORY, not on the file, so a mode-600 token in a
    group-writable directory can be removed and replaced by anyone who can
    write that directory -- and the brain would then read an attacker's token
    from a file whose own mode looks perfect. Asserting the file's mode alone
    is an assertion about the weaker half (gx10-1's wording, 2026-10-17).

    **MEASURED EXPOSURE, STATED HONESTLY: there is none on either box today.**
    `~/.local/state/hexapod` is mode 775 on both, and it is enclosed by a
    `~/.local/state` at 700, so nothing but the owner can traverse to it
    whatever the inner mode says; and the owning group has exactly one
    member, the owner. So this closes a hazard the enclosing permissions
    currently MASK rather than one that is live.

    It is kept for the reason that survives that, and is strengthened by it:
    the masking is a property of these two boxes today that neither this
    function nor its test can see, and it changes without anyone noticing --
    a `.local/state` that became 755, a second member in the group, or this
    code running anywhere else. A writer that asserts its parent is the only
    thing that would notice.
    """
    mode = stat.S_IMODE(path.parent.stat().st_mode)
    if mode & (stat.S_IWGRP | stat.S_IWOTH):
        raise OSError(
            f"{path.parent} is mode {mode:o}: a token there could be unlinked "
            "and replaced by someone who cannot read it. Use a directory only "
            "the owner can write (700).")


def write_token(path: pathlib.Path, token: str) -> None:
    """Write the token 0600, asserting the mode AFTER the write.

    The mode is set on the descriptor at creation (`os.open` with 0o600) AND
    read back, because `chmod` after `write_text` leaves a window in which the
    file exists at the umask's mode, and because a post-condition that names
    the state it compares to is the only kind this repo trusts.
    """
    #: 0700 WHEN WE CREATE IT, so the parent is tight by construction rather
    #: than by the operator having read this file. `mkdir` applies the umask,
    #: which is 0002 on these boxes, so the mode is set explicitly after.
    if not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(path.parent, 0o700)
    #: **BEFORE THE WRITE, AND THAT ORDER IS THE WHOLE GUARD.** The first
    #: version of this checked the parent AFTER writing, so driving it
    #: against a 775 directory raised the right refusal with the token
    #: already on disk in the directory the refusal was about -- a
    #: post-condition that detects the hazard by creating it. Found by
    #: running it rather than by the unit arm, which asserted the raise and
    #: not the absence of the file.
    _assert_parent_tight(path)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, token.encode("utf-8"))
    finally:
        os.close(fd)
    os.chmod(path, 0o600)
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode != 0o600:
        raise OSError(f"{path} is mode {mode:o} after the write, wanted 600")
    #: AND AGAIN AFTER, cheap, because the parent could have been loosened
    #: between the two; the one above is what prevents the write, this one
    #: is what notices a race.
    _assert_parent_tight(path)


def resolve_zone(name: str, zones: Sequence[str]) -> tuple[str | None, str]:
    """`(zone, error)`. Exact first, then substring, ambiguity REFUSED.

    An ambiguous name names its candidates rather than picking one: choosing
    silently is how a request for "the office" starts music in the bedroom,
    and the model can ask again with a longer name in one turn.
    """
    wanted = (name or "").strip()
    if not wanted:
        return None, "no zone given"
    for zone in zones:
        if zone.lower() == wanted.lower():
            return zone, ""
    hits = [z for z in zones if wanted.lower() in z.lower()]
    if len(hits) == 1:
        return hits[0], ""
    if not hits:
        if not zones:
            return None, f"no zone called {wanted!r} and the core listed none"
        return None, (f"no zone called {wanted!r}; the zones are "
                      + ", ".join(sorted(zones)))
    return None, (f"{wanted!r} matches more than one zone: "
                  + ", ".join(sorted(hits)) + " -- say which")


#: TASK 222. The `websocket-client` releases this wrapper is known correct for,
#: and the upstream lines it stands in front of, DATED -- so it does not become
#: the next `v0.49` comment, which is the thing it exists to repair.
#:
#: Measured 2026-10-19 on gx10-2: `roonapi` 0.1.6, `websocket-client` 1.9.2.
#: `roonapi/roonapisocket.py:122-127`:
#:
#:     def on_message(self, w_socket, message=None):
#:         if not message:
#:             message = w_socket   # compatability fix ... websocket-client v0.49
#:         try:
#:             message = message.decode("utf-8")
#:
#: That shim is for websocket-client 0.49, which called `on_message(message)`
#: with ONE argument. 1.9.2 always passes two: `_app.py:498` is
#: `self._callback(self.on_message, data)` and `_callback` (`:682-685`) calls
#: `callback(self, *args)`. So `message` is never None here -- but it IS falsy
#: for an empty frame, the shim substitutes the `WebSocketApp`, and
#: `.decode` raises `AttributeError: 'WebSocketApp' object has no attribute
#: 'decode'`. websocket-client catches it (`_app.py:687`), calls `on_error`,
#: the socket is torn down, the client reconnects, and the next keepalive does
#: it again: 3,120 exceptions and 3,187 `Socket connection lost` in 140
#: minutes (gx10-1, 2026-10-18 00:09-02:28Z).
#:
#: WHY ONLY EMPTY FRAMES DIE, which the version range turns on: at `:496-497`
#: a TEXT frame is already `str` by the time it reaches the callback, and
#: `str` has no `.decode` either -- so if Roon sent text, EVERY frame would
#: raise. gx10-1 measured 6,240 of 6,240 failures on the `'WebSocketApp'`
#: branch and 0 on the `'str'` branch, which says Roon sends BINARY frames:
#: `bytes` keep `.decode`, so a real payload works and only `b""` does not.
ROON_WS_CLIENT_MEASURED = "1.9.2"
ROON_API_MEASURED = "0.1.6"
#: Boot-wide and on the CLASS, never on an instance: the instance is replaced
#: on every reconnect (see `install_keepalive_fix`), so a per-instance counter
#: would reset at exactly the event worth counting.
EMPTY_FRAMES_DROPPED = "roon.empty_frames_dropped"


#: ======================================================================
#: TASK 292: THE CLIENT LEAK, AND THE INSTRUMENT THAT CATCHES ITS RETURN
#:
#: THE DEFECT, MEASURED BEFORE IT WAS FIXED (results 290 section 1.2a,
#: gx10-1, 2026-10-26). `roonapi.RoonApi.__init__` starts one
#: `_socket_watcher` daemon thread per client and nothing but `RoonApi.stop()`
#: ever ends it, so a client dropped on the floor reconnects for the life of
#: the process. Both of this module's construction sites built a NEW
#: `RoonAdapter` -- and therefore, on first use, a new `RoonApi` -- per call,
#: so clients accumulated on a fixed clock: one at 05:30:00Z, eight at
#: 06:33Z, 23 reconnect cycles a minute between them, and every Roon call
#: inside that `Connection is not (yet) ready!`. A brain restart emptied the
#: pile and it refilled.
#:
#: THE CURE IS A HOLDER, NOT A CACHE INSIDE THE ADAPTER. `RoonAdapter.connect`
#: already memoised per ADAPTER; what leaked was the adapter. `RoonClients`
#: below holds ONE adapter per core for the life of the process, hands the
#: same one to every caller, and CLOSES the previous client on any rebuild --
#: a rebuild that leaves the old client open is the same leak in a new place.
#:
#: AND AN INSTRUMENT, because the first storm was found by Ryan noticing the
#: music had stopped. `SocketWatch` counts the library's own unexpected
#: disconnects at a line this file owns.
#: ======================================================================

#: MEASURED, results 290 section 1.2a: pairing each `Will try to reconnect in
#: 20s` with the `Session unexpectedly disconnected!` that followed it gave,
#: over the last 30 pairs, min 21.014 s, median 21.018 s, max 21.037 s. The
#: library sleeps `while count < 21: time.sleep(1)` before `_server_setup`
#: (`roonapi/roonapi.py`, `_socket_watcher`), so ONE reconnect loop can
#: produce at most one cycle per 21.02 s. Nothing waits on this value; it is
#: the divisor the threshold below is derived from.
RECONNECT_PERIOD_S = 21.02

#: The window the detector counts in. Sixty seconds because that is the unit
#: the one measurement of a storm is stated in -- 23 cycles per minute at
#: eight concurrent loops, results 290 section 1.2a -- so the threshold is
#: comparable with the measurement without a conversion in between.
STORM_WINDOW_S = 60.0

#: THE THRESHOLD, DERIVED RATHER THAN CHOSEN. In `STORM_WINDOW_S` one
#: reconnect loop can produce at most `ceil(60 / 21.014) + 1 = 4` cycles
#: (three whole periods plus a boundary straddle), so two concurrent loops can
#: produce at most 8. NINE cannot be reached by fewer than three concurrent
#: loops, which means a core that has genuinely gone away -- one client,
#: reconnecting for ever -- never trips it, and neither does one client that
#: loses its socket while a second is being built. The healthy base rate the
#: zero is read against is ZERO: the 06:44:55Z child had 0 cycles at +15 min
#: and the two read-only probes saw 0 of 38 (results 290 sections 1.2a, 2.8).
#: At the measured storm rate of 23 a minute this fires about 24 s in.
STORM_RECONNECTS = 9

#: After a rebuild, one whole accrual interval must pass before another is
#: allowed. 600 s is that interval measured and not a round number: the
#: scrobble job is `*/10` (`brain/mind_loop/briefing_music.py`,
#: `SCROBBLE_CRON`) and the integration probe's backoff maximum is 600 s
#: (`integrations/base.py`, `MAX_INTERVAL_S`), so one hold covers exactly one
#: opportunity for a leak to accrue by some other route. A second storm
#: inside it is a storm the rebuild did not cure, and we stop trying.
STORM_HOLD_S = 600.0

#: THREE STATES WHERE THERE ARE THREE, plus the fault itself. `ok` is a claim
#: about the sockets and is made only when the sockets were observable;
#: `unreadable` is the detector saying it cannot see (the keepalive class is
#: not installed, so no disconnect would ever reach the counter and a zero
#: would be a lie); `not_applicable` is no client having connected in this
#: process at all, which is the state of every box with no Roon core and of
#: every minute before the first probe.
STORM_OK = "ok"
STORM_UNREADABLE = "unreadable"
STORM_NOT_APPLICABLE = "not_applicable"
STORM_ACTIVE = "storm"
STORM_STATES = (STORM_OK, STORM_UNREADABLE, STORM_NOT_APPLICABLE, STORM_ACTIVE)

#: The countable row. One per decision, never one per sweep.
STORM_EVENT = "roon_socket_storm"
STORM_SOURCE = "integration"
STORM_WRITER = "brain.integrations.roon"
STORM_ACTION_REBUILT = "rebuilt"
STORM_ACTION_HALTED = "halted"

STORM_UNREADABLE_WHY = (
    "the keepalive socket class is not installed, so a disconnect would not "
    "be counted and a zero would not be a reading"
)
STORM_NOT_APPLICABLE_WHY = "no Roon client has connected in this process"

#: What the Self block prints once the rebuild has been tried and failed.
STORM_HALTED_LINE = (
    "Music control is unreliable: the connection to the Roon core keeps "
    "dropping, and rebuilding it did not help."
)
STORM_HALTED_DETAIL = (
    "a second socket storm inside the hold; the client will not be rebuilt "
    "again"
)


class SocketWatch:
    """What the Roon sockets did, so that an ABSENCE of flapping is a reading.

    **THE COUNTER IS BOOT-WIDE AND ON THIS OBJECT, NOT ON A SOCKET.** The
    socket instance is replaced on every reconnect (`_server_setup` builds a
    new one), so a per-instance counter would reset at exactly the event worth
    counting -- the same reasoning `EMPTY_FRAMES_DROPPED` is written down for,
    and the reason this is a module singleton rather than an adapter field.

    **AND IT REFUSES TO SAY "NO STORM" ABOUT SOMETHING IT CANNOT SEE.** A
    detector that answers `0` whether it is watching a quiet core or watching
    nothing at all is the control-whose-subject-already-exited fault: it
    agrees with every verdict. `reading()` therefore has three non-fault
    answers, and the `ok` one is reachable only after a client has been seen
    to connect through the installed class.
    """

    def __init__(self, *, clock: Any = None, window_s: float = STORM_WINDOW_S,
                 threshold: int = STORM_RECONNECTS) -> None:
        #: Monotonic by default: a wall clock stepping backwards would empty
        #: the window and a step forward would empty it twice.
        self._clock = clock or time.monotonic
        self.window_s = float(window_s)
        self.threshold = int(threshold)
        self._lock = threading.Lock()
        self._events: deque[float] = deque()
        #: `None` = the installer has not run. Three-valued on purpose: "not
        #: installed yet" and "installed and failed" are both unreadable, but
        #: only the second has a reason worth printing.
        self._installed: bool | None = None
        self._why = ""
        self.disconnects = 0
        self.clients = 0

    # ------------------------------------------------------- what reports in

    def note_install(self, ok: bool, why: str = "") -> None:
        with self._lock:
            self._installed = bool(ok)
            self._why = "" if ok else (why or STORM_UNREADABLE_WHY)

    def note_client(self) -> int:
        """A client CONNECTED. The proof the subject exists."""
        with self._lock:
            self.clients += 1
            return self.clients

    def note_disconnect(self, at: float | None = None) -> int:
        at = self._clock() if at is None else float(at)
        with self._lock:
            self.disconnects += 1
            self._events.append(at)
            self._prune(at)
            return len(self._events)

    def clear_window(self) -> None:
        """Start the next window empty, after a rebuild has reaped the fliers.

        The boot-wide `disconnects` total is deliberately NOT cleared: it is
        the number a census asks for, and a counter a repair resets is a
        counter that cannot show the repair ran.
        """
        with self._lock:
            self._events.clear()

    # ------------------------------------------------------------ the verdict

    def _prune(self, at: float) -> None:
        cut = at - self.window_s
        while self._events and self._events[0] < cut:
            self._events.popleft()

    def reading(self, now: float | None = None) -> dict[str, Any]:
        """One of `STORM_STATES`, with the count that justifies it.

        `reconnects` is `None` under `unreadable` and never `0`: a number
        there would be read as "none happened", which is the one thing this
        state exists to refuse to say.
        """
        at = self._clock() if now is None else float(now)
        with self._lock:
            self._prune(at)
            count = len(self._events)
            installed, why = self._installed, self._why
            clients, total = self.clients, self.disconnects
        row: dict[str, Any] = {
            "window_s": self.window_s,
            "threshold": self.threshold,
            "clients": clients,
            "disconnects": total,
        }
        if installed is not True:
            return {"state": STORM_UNREADABLE, "reconnects": None,
                    "why": why or STORM_UNREADABLE_WHY, **row}
        #: **THE POSITIVE OBSERVATION IS CHECKED FIRST, AND THE ORDER IS THE
        #: WHOLE RULE.** A storm is something SEEN and needs no corroborating
        #: client count; it is the NEGATIVE claim -- "no storm" -- that has to
        #: prove its subject was there to be seen. Taking `not_applicable`
        #: first would let a count of nine be reported as "nothing to watch"
        #: if `note_client` had ever failed, which is the control that agrees
        #: with every verdict.
        if count >= self.threshold:
            return {"state": STORM_ACTIVE, "reconnects": count, "why": "", **row}
        if clients == 0:
            return {"state": STORM_NOT_APPLICABLE, "reconnects": count,
                    "why": STORM_NOT_APPLICABLE_WHY, **row}
        return {"state": STORM_OK, "reconnects": count, "why": "", **row}

    def reset(self) -> None:
        """For a test that owns this singleton, and for nothing else."""
        with self._lock:
            self._events.clear()
            self._installed = None
            self._why = ""
            self.disconnects = 0
            self.clients = 0


#: The one watch. A test swaps and restores it through its own fixture.
SOCKET_WATCH = SocketWatch()


def keepalive_safe_socket_class(base: type, *, watch: Any = None) -> type:
    """`base` with the empty-frame substitution removed, and the flap counted.

    A falsy payload is DROPPED, never substituted: an empty frame carries no
    Roon message, so there is nothing to parse and nothing to report. A real
    payload goes to the library untouched -- this wrapper does not re-implement
    the decode, the parse or the dispatch, because the only line that is wrong
    is the substitution.

    **AND, SINCE 292, ONE MORE OVERRIDE, WHICH ADDS NO BEHAVIOUR.** `run()`
    calls `super().run()` and then reports to `SocketWatch` whether the socket
    died unexpectedly. The discriminator is the library's own: `run()` sets
    `failed_state = True` only on the branch that logs `Session unexpectedly
    disconnected!`, and a socket WE stopped took the `_exit` branch and leaves
    it False -- so our own reaping is not counted as a flap, which is what a
    detector that rebuilds the client has to get right or it feeds itself.
    `watch` is resolved at call time, not at class-build time, so a test that
    swaps the module singleton is watching the sockets this class makes.
    """

    class KeepaliveSafeRoonSocket(base):  # type: ignore[valid-type,misc]
        """`roonapi`'s socket, minus the 0.49 shim. Task 222."""

        #: Class-level for the reason above; read off `/health` by name.
        empty_frames_dropped = 0

        def on_message(self, w_socket: Any, message: Any = None) -> Any:
            if not message:
                #: THE CLASS BY NAME, NOT `type(self)`: `type(self)` writes the
                #: attribute onto whatever subclass the instance really is, so
                #: a subclass would silently start its own count at zero and
                #: this one would read 0 for ever. Found by driving the counter
                #: through a subclass rather than by reading the line.
                KeepaliveSafeRoonSocket.empty_frames_dropped += 1
                return None
            return super().on_message(w_socket, message)

        def on_error(self, w_socket: Any, error: Any = None) -> Any:
            """BRIEF 609: the error is kept in words (`socket_error_why`) for
            the outage the socket's end reports; the library's line stays."""
            with contextlib.suppress(Exception):
                self._hexapod_why = socket_error_why(error if error else w_socket)
            return super().on_error(w_socket, error)

        def run(self) -> Any:
            """The library's socket thread, with the unexpected death counted.

            In a `finally`, because a `run_forever` that raises is also a
            socket that is gone; `failed_state` is False on that path, so the
            count stays honest about which deaths the library itself calls
            unexpected.
            """
            try:
                return super().run()
            finally:
                if getattr(self, "failed_state", False):
                    seen = watch if watch is not None else SOCKET_WATCH
                    with contextlib.suppress(Exception):
                        seen.note_disconnect()
                    #: BRIEF 609: the client's paced reconnect is woken by
                    #: this end, not by a poll of `failed_state`.
                    ended = getattr(self, "_hexapod_ended", None)
                    if callable(ended):
                        with contextlib.suppress(Exception):
                            ended(self)

    return KeepaliveSafeRoonSocket


def install_keepalive_fix(roonapi_mod: Any = None, *,
                          watch: Any = None) -> type | None:
    """Make every FUTURE socket a keepalive-safe one. Idempotent; never raises.

    **THE SEAM IS THE MODULE ATTRIBUTE, AND THE REASON IS THE RECONNECT.**
    `RoonApi` takes no socket class and no socket instance: `roonapi.py:842`
    hardcodes `self._roonsocket = RoonApiWebSocket(ws_address)` inside
    `_server_setup`. So the obvious fix -- wrap the callback on the live object
    after `connect()`, at `api._roonsocket._socket.on_message` -- is reachable
    (`WebSocketApp` stores it as a plain attribute at `_app.py:149` and reads it
    at dispatch, `:498`) AND WRONG: `_socket_watcher` (`roonapi.py:1003-1013`)
    calls `_server_setup` AGAIN on a lost connection, which builds a new
    `RoonApiWebSocket` and a new `WebSocketApp`, so an instance-level wrapper is
    gone at the first reconnect -- the very event this brief is about. It would
    have tested green and evaporated in the field.

    `roonapi/roonapi.py:15` does `from .roonapisocket import RoonApiWebSocket`,
    binding the name in that module, and `_server_setup` resolves it at CALL
    time. Rebinding it to the subclass therefore covers the first connection and
    every reconnection after it.

    Returns the installed class, or None when the library is absent or its shape
    has changed. Never raises: a music link is not worth a brain that will not
    start.
    """
    seen = watch if watch is not None else SOCKET_WATCH
    try:
        if roonapi_mod is None:
            from roonapi import roonapi as roonapi_mod  # type: ignore[no-redef]
        base = getattr(roonapi_mod, "RoonApiWebSocket", None)
        if not isinstance(base, type):
            log.warning("roon: no RoonApiWebSocket to wrap; keepalive fix NOT "
                        "installed (roonapi's shape has changed)")
            seen.note_install(False, "roonapi has no RoonApiWebSocket to wrap")
            return None
        #: Idempotent, and by a MARKER rather than by the class's name: a second
        #: install would otherwise subclass our own subclass on every connect
        #: and grow a chain one deep per call.
        if getattr(base, "_hexapod_keepalive_safe", False):
            quiet_library_lines()
            seen.note_install(True)
            return base
        quiet_library_lines()
        wrapped = keepalive_safe_socket_class(base, watch=watch)
        wrapped._hexapod_keepalive_safe = True  # type: ignore[attr-defined]
        roonapi_mod.RoonApiWebSocket = wrapped
        #: 292: THE DETECTOR'S OWN PRECONDITION. Until this line has run,
        #: nothing would ever report a disconnect, so `SocketWatch.reading()`
        #: answers `unreadable` rather than "no storm". The installer is the
        #: only place that knows, so it is the place that says so.
        seen.note_install(True)
        return wrapped
    except Exception as exc:  # noqa: BLE001 - never costs the brain its start
        log.warning("roon: the keepalive fix could not be installed: %s: %s",
                    type(exc).__name__, exc)
        seen.note_install(False, f"{type(exc).__name__}: {exc}")
        return None


@dataclasses.dataclass
class BrowseMarks:
    """What the library's poll did during ONE tool call. Task 287.

    **ONE PER CALL, HANDED DOWN, NEVER AN ATTRIBUTE ON THE ADAPTER.** The
    adapter is built once and every tool executor runs its blocking calls in
    a thread (`asyncio.to_thread`), so two overlapping searches would share
    any instance attribute and the second would read the first's retries. A
    fresh instance created by the executor and passed into the adapter cannot
    race: the only writer is the thread that owns it.

    `attempts` counts library calls ISSUED, re-reads included; `retries`
    counts calls whose first reading expired; `abandoned` counts calls whose
    SECOND reading expired too. `ms` is every attempt in order, so the pair
    of durations behind a retry is on the record and not just the fact of it.
    """

    attempts: int = 0
    retries: int = 0
    abandoned: int = 0
    ms: list[int] = dataclasses.field(default_factory=list)
    #: **293 PART 3: `None` IS NOT `[]`.** `None` means no level was recorded
    #: on this call -- either nothing stopped, or the core never answered and
    #: there was no page to read. `[]` means the core DID answer and the level
    #: it answered with was empty. An absence and a zero are the same word in
    #: the fault family this repository keeps paying for, so they are two
    #: values here and the three states are told apart on the row:
    #:
    #:   ok, no page           the action was found and fired
    #:   action_missing + page the level was READ and held no such action
    #:   timeout, no page      the level could not be read at all
    #:                         (`browse_state` is `abandoned`)
    offered: list[dict[str, str]] | None = None
    #: What the CORE said the level holds, against what we loaded. A page
    #: bounded by `BROWSE_PAGE` that reports only its own rows cannot say it
    #: was bounded; `None` when the core's answer did not carry a count.
    offered_count: int | None = None
    #: The action title fired, by both play paths, so one census column
    #: answers for both tools.
    action_fired: str | None = None

    def note_offered(self, items: Sequence[Mapping[str, Any]]) -> None:
        """Record the level a refusal stopped on, WHOLE. 293 part 3.

        Whole, where `_shape` is bounded at `BROWSE_OFFERED_MAX` and then cut
        again at 200 characters on the way into `error`: a refusal whose
        evidence lives only in the sentence is a refusal nobody can diagnose,
        and the page here is the instrument results 290 section 2.10 asks
        for. The bound is the load's own `count`, so there is one.
        """
        self.offered = [{"title": str(i.get("title") or ""),
                         "hint": str(i.get("hint") or "")} for i in items]

    @property
    def state(self) -> str:
        """One of `BROWSE_STATES`. **ABANDONED WINS**: a call that was
        re-read and still expired is not a recovery, and reporting it as one
        is how "we stopped listening" gets filed as a success."""
        if self.abandoned:
            return BROWSE_ABANDONED
        return BROWSE_RETRIED if self.retries else BROWSE_ANSWERED

    def row(self) -> dict[str, Any]:
        """The fields every Roon tool answer carries, success or refusal.

        On a refusal too, deliberately: a `timeout` whose marks say one
        attempt is a different fault from one whose marks say four, and the
        row that only appeared on success could not tell them apart.
        """
        return {BROWSE_RETRIED_KEY: bool(self.retries),
                BROWSE_STATE_KEY: self.state,
                BROWSE_CALLS_KEY: self.attempts,
                BROWSE_MS_KEY: list(self.ms),
                OFFERED_KEY: (None if self.offered is None
                              else [dict(i) for i in self.offered]),
                OFFERED_COUNT_KEY: self.offered_count,
                ACTION_FIRED_KEY: self.action_fired}


def read_twice(call: Any, opts: Mapping[str, Any],
               marks: BrowseMarks) -> Mapping[str, Any] | None:
    """One library call, read a SECOND TIME if the first reading expired. 287.

    **A RETRY IS A SECOND READING, NOT A LOUDER ONE.** `roonapi`'s `_request`
    deletes its pending entry when the poll expires, so there is nothing left
    to wait longer for: the recovery is a new request, and the second one
    finds the work the first one started already done in the core (results
    286 section 3.6 measured exactly that -- `no_results` at 2,628 ms, `ok` at
    1,711 ms, same query).

    **THE SAME `opts`, FIELD FOR FIELD.** `multi_session_key` and `item_key`
    are not recomputed and not advanced: the walk stays where it was, so the
    second reading asks the question the first one asked. A copy goes to the
    library on each attempt so a library that mutated its argument could not
    change what the retry sends.

    **AND IT IS NEVER GIVEN AN ACTION TO RE-ISSUE.** Every call routed
    through here is a read -- a `pop_all` search, a browse into a LIST, or a
    `browse_load`. `play_key`'s action browse is deliberately NOT routed
    here: re-issuing a browse whose first attempt may already have reached
    the core would be a second play, which is the one failure 221 built the
    stale-key refusal to prevent.

    Returns the mapping the core sent, or `None` when both readings expired.
    """
    for attempt in range(1, BROWSE_ATTEMPTS + 1):
        started = time.monotonic()
        answer = call(dict(opts))
        marks.attempts += 1
        marks.ms.append(int(round((time.monotonic() - started) * 1000)))
        if isinstance(answer, Mapping):
            return answer
        if attempt < BROWSE_ATTEMPTS:
            marks.retries += 1
    marks.abandoned += 1
    return None


def fire_action(call: Any, opts: Mapping[str, Any]) -> str:
    """Browse ONE item whose hint is `action`. That browse IS the play. 293.

    **ISSUED ONCE, READ ONCE, AND NEVER ROUTED THROUGH `read_twice`.** 287's
    carve-out in one function so there is one place to point a source
    assertion at: re-issuing a browse whose first attempt may already have
    reached the core would be a second play, which is the failure 221 built
    the stale-key refusal to prevent. There is nothing to re-read either --
    `roonapi`'s `_request` deletes its pending entry when the poll expires
    (results 287 section 1.1, read at the installed source), so a second
    reading is necessarily a second REQUEST.

    **AND THE ANSWER IS READ, WHICH IS THE WHOLE POINT.** `play_key` threw it
    away and returned `True`, so the robot said "Starting it" with no idea
    whether anything had started (results 290 sections 1.3 and 1.5, where it
    said exactly that and nothing played). Returns `ACTION_CONFIRMED` when
    the core answered this browse and `ACTION_UNCONFIRMED` when the poll
    expired -- the one state where "the core never got it" and "the core got
    it and played" cannot be told apart from here, named rather than folded
    into either.
    """
    answer = call(dict(opts))
    return ACTION_CONFIRMED if isinstance(answer, Mapping) else ACTION_UNCONFIRMED


def _level_count(answer: Mapping[str, Any] | None) -> int | None:
    """`list.count` off a browse answer, or None when the core did not say.

    None and 0 are kept apart on purpose: `0` is the core calling the level
    empty and `None` is the core not having told us, and a walk that treats
    the second as the first stops looking after one page for no reason.
    """
    if not isinstance(answer, Mapping):
        return None
    level = answer.get("list")
    value = level.get("count") if isinstance(level, Mapping) else None
    return int(value) if isinstance(value, int) and not isinstance(value, bool) else None


def say_action(action: str, title: str) -> str:
    """The robot's own words for the action that fired. 293's album leg.

    **AN UNKNOWN TITLE IS NAMED, NOT PARAPHRASED.** `ACTION_SAID` holds
    the titles this repository has READ off Ryan's core (results 290
    section 2.7's four, plus `Shuffle` from row 1187); a core offering a
    fifth gets its title quoted back rather than a verb we invented for
    it, because the one thing the reply must not do is describe an action
    nobody has measured.
    """
    want = str(action).strip()
    word = next((w for t, w in ACTION_SAID.items()
                 if t.lower() == want.lower()), None)
    return f"{word} {title}" if word else f"{want}: {title}"


class ReadOnlyBrowseError(LookupError):
    """`roon_browse` was asked to walk into something that would PLAY. 287.

    Browsing an item whose hint is `action` IS the play (it is `play_key`'s
    last step) and an `action_list` is one level above it. The read tool
    refuses rather than entering, so "read-only" is a property of this code
    and not a sentence in a tool description.
    """


#: BRIEF 393: how long a close waits for the core's close frame. `roonapi`
#: 0.1.6's `RoonApiWebSocket.stop()` calls `WebSocketApp.close()` with no
#: arguments, and `websocket-client` 1.9.2's `WebSocket.close(timeout=3)` then
#: reads frames for up to 3 s waiting for the reply. The reply never reaches
#: that read: the socket's own `run_forever` thread is reading the same
#: connection and takes it. So every close of a connected client cost exactly
#: 3 s on the calling thread -- at shutdown, the brain's event loop
#: (`Brain.stop` -> `integrations.aclose` -> `RoonClients.close_all`), which is
#: the "shutdown did not finish inside its 3.0 s budget; last step 'stop'" line
#: of every restart since 292 (2026-10-29), and absent exactly when the child
#: had never opened a client (the scrobbler's cron is 06-23 local). Zero: the
#: close frame is still SENT, then the socket is shut down at once.
CLOSE_WAIT_S = 0.0


def stop_without_close_wait(api: Any, *, wait_s: float = CLOSE_WAIT_S) -> bool:
    """`RoonApi.stop()` without the 3 s close-frame wait. True if it applied.

    What `RoonApi.stop()` does, in its order, against roonapi 0.1.6: mark the
    client exiting (`_exit`, which the `_socket_watcher` thread tests before it
    reconnects), mark the socket thread exiting (so `run()` takes the "socket
    connection closed" branch and not "unexpectedly disconnected"), then close
    the `WebSocketApp` -- here with `timeout=wait_s` instead of the library's
    3 s. The unsubscribes `RoonApiWebSocket.stop()` sends first are skipped:
    the core drops a connection's subscriptions with the connection.

    False, and nothing touched, when the client is not that shape (a test
    double, a future roonapi), so the caller falls back to `stop()`.
    """
    sock = getattr(api, "_roonsocket", None)
    app = getattr(sock, "_socket", None)
    close = getattr(app, "close", None)
    if sock is None or not callable(close):
        return False
    api._exit = True
    sock._exit = True
    #: BRIEF 609: the paced reconnect waits on its outage, not on `_exit`.
    wake = getattr(api, "_hexapod_wake", None)
    if callable(wake):
        with contextlib.suppress(Exception):
            wake()
    close(timeout=float(wait_s))
    return True


#: ======================================================================
#: BRIEF 510: THE LINK SAYS WHAT IT IS, AND THE ZONE IS LISTENED TO
#:
#: STEP 0 (gx10-1, 2026-11-16): from the last scrobble (2026-11-08T17:30Z)
#: the link never dropped for long and was never refused -- every boot
#: connected, every tick read the Office zone `stopped` -- and "Fix You"
#: played between the 20:10Z and 20:20Z ticks. The scrobbler SAMPLED the
#: client's cached zone every ten minutes and never listened to the zone
#: subscription the client already holds, so a track shorter than the gap
#: was never seen. So: the zone's changes are listened to (`listen`), the
#: tick ASKS the core (`ask_zones`, the core's own `get_zones`, not the
#: cache), and the link reads one of three states, on `/health`.
#: ======================================================================

LINK_LINKED = "linked"
LINK_UNLINKED = "unlinked"
LINK_UNAUTHORISED = "unauthorised"
LINK_STATES = (LINK_LINKED, LINK_UNLINKED, LINK_UNAUTHORISED)

#: How long a connect waits for the core to REGISTER the extension. The
#: library's `blocking_init` waits for ever, so a core that answers and never
#: registers us (the extension disabled, its authorisation revoked) held the
#: scrobble's thread for ever and, since `_api` stayed None, built one more
#: blocked client per tick. Ten seconds: a registered extension's handshake
#: is one round trip on the LAN; this bounds a read, not an outage.
REGISTER_WAIT_S = 10.0

#: Ryan's one sentence, carried on the reading so `/health` says where.
ENABLE_WHERE = "Roon, Settings, Extensions: enable \"Hexapod\""
NO_TOKEN_WHY = ("no token file: the extension has never been enabled (" +
                ENABLE_WHERE + ")")
UNREGISTERED_WHY = ("the core answers and has not registered the extension (" +
                    ENABLE_WHERE + ")")
SILENT_WHY = "the socket was open and the core did not answer a zone read"
CLOSED_WHY = "the socket to the core is closed; the client is reconnecting"
NOT_CONNECTED_WHY = "the core has not answered the extension's socket"
NOT_READ_WHY = "not read since this brain started"


#: ======================================================================
#: BRIEF 609: A ROUTE THAT ANSWERS 503 IS COMING UP OR AWAY, AND SAYS SO
#:
#: STEP 1 (gx10-1, its rows and logs since 2026-11-17): 15 Roon tool calls,
#: every one an inner-life pass's on `reachy-iv` (12 ok, 2 `no_results`, 1
#: `heading_missing`), none of his and none a 503; the brain's own polls (983
#: probes, 773 scrobbles) all answered. The only 503s were two WebSocket
#: handshakes, 2026-11-22T01:17:25Z and 01:17:48Z, made by `roonapi`'s own
#: reconnect thread after the core reset the socket at 01:17:03Z (the CORE
#: restarting, 9 min after the brain's 01:08:15Z start); linked again at
#: 01:18:11Z. That outage of 68 s wrote 12 WARNING and 3 ERROR lines, one set
#: per 21 s reconnect. And `RoonApi.__init__` starts that reconnect thread only
#: AFTER its blocking wait for registration, so a FIRST socket that meets a
#: 503 (the core still coming up when the brain starts) is never retried: the
#: construction waits for ever and every later call reads unlinked.
#:
#: So the reconnect is ours (`paced_api_class`): it starts with the first
#: socket, is woken by the socket's own end (no 2 s poll), and waits by the
#: outage's PRESSURE: each failed attempt adds `OUTAGE_W`, halving every
#: `OUTAGE_HL_S`, and the next attempt is `RETRY_S` times the pressure away,
#: so a core that stays away is asked less and less often and one that comes
#: back is asked at the library's own pace. The outage says ONE WARNING, when
#: its pressure first reaches `OUTAGE_WARN`; a come-up that answers sooner is
#: INFO, never a fault. No timer, counter or cap.
#: ======================================================================

#: What one failed attempt adds to the outage's pressure.
OUTAGE_W = 1.0
#: The pressure halves every half hour (608's `ROUTE_REFUSED_HL_S`): an
#: outage that has been quiet that long is asked about at nearly the
#: library's pace again.
OUTAGE_HL_S = 1800.0
#: The pressure at which an outage is a fault worth one WARNING: three failed
#: attempts close together, about a minute of a core not answering. The
#: core's own restart on 11-22 (a reset and two 503s, 68 s) stays under it.
OUTAGE_WARN = 3.0
#: The next attempt is this many seconds per unit of pressure away: the
#: library's own measured period (`RECONNECT_PERIOD_S`), so the first retry
#: is where it always was.
RETRY_S = RECONNECT_PERIOD_S
#: Why, when the core answered the handshake 503.
STARTING_WHY = ("the music system answered 503 (Service Unavailable): it is "
                "starting up or busy")


def socket_error_why(error: Any) -> str:
    """BRIEF 609: a socket error in words. A handshake 503 is the core coming
    up; anything else is named by its class."""
    status = getattr(error, "status_code", None)
    if status == 503 or "Handshake status 503" in str(error or ""):
        return STARTING_WHY
    if status is not None:
        return f"the music system answered the connection with HTTP {status}"
    return sanitize_error(f"{type(error).__name__}: {error}") if error else CLOSED_WHY


class RoonOutage:
    """BRIEF 609: one client's outage, as pressure. Thread-safe.

    `failed` is a socket that ended or an attempt that could not open one;
    `ready` is the core registering the extension. Between them the outage is
    down, its next attempt is `due`, and a waiter (`wait_ready`, `wait_due`)
    is woken by either. Nothing here sleeps of its own accord."""

    def __init__(self, address: str = "", *, clock: Any = None,
                 retry_s: float | None = None) -> None:
        self.address = address
        self._clock = clock or time.monotonic
        self.retry_s = float(RETRY_S if retry_s is None else retry_s)
        self._cond = threading.Condition()
        self._p = 0.0
        self._p_at: float | None = None
        self.since: float | None = None
        self.why = ""
        self.warned = False
        self.due: float | None = None
        self.ever_ready = False

    def now(self) -> float:
        return float(self._clock())

    def pressure(self, now: float | None = None) -> float:
        from mind.common import pressure

        at = self.now() if now is None else float(now)
        with self._cond:
            return pressure(self._p_at, now=at, weight=self._p, half_life=OUTAGE_HL_S)

    def down(self) -> bool:
        with self._cond:
            return self.since is not None

    def retry_in(self, now: float | None = None) -> float:
        at = self.now() if now is None else float(now)
        with self._cond:
            return 0.0 if self.due is None else max(0.0, self.due - at)

    def failed(self, why: str, now: float | None = None) -> float:
        """An attempt failed. Returns the wait until the next one."""
        at = self.now() if now is None else float(now)
        p = self.pressure(at) + OUTAGE_W
        with self._cond:
            self._p, self._p_at = p, at
            first = self.since is None
            if first:
                self.since = at
            self.why = why or CLOSED_WHY
            wait = self.retry_s * p
            self.due = at + wait
            warn = not self.warned and p >= OUTAGE_WARN
            if warn:
                self.warned = True
            since = self.since
            self._cond.notify_all()
        if warn:
            log.warning("roon: the music system at %s has not answered for %.0f s (%s); "
                        "it is asked again less often while it stays away, next in %.0f s",
                        self.address, at - since, self.why, wait)
        else:
            log.info("roon: the music system at %s did not answer (%s)%s; asked again "
                     "in %.0f s", self.address, self.why,
                     " -- coming up" if first and not self.ever_ready else "", wait)
        return wait

    def ready(self, now: float | None = None) -> None:
        """The core registered us: the outage, if any, is over."""
        at = self.now() if now is None else float(now)
        with self._cond:
            since, self.since = self.since, None
            self._p, self._p_at, self.due = 0.0, None, None
            self.warned, self.why = False, ""
            self.ever_ready = True
            self._cond.notify_all()
        if since is not None:
            log.info("roon: the music system at %s answered again after %.0f s",
                     self.address, at - since)

    def wake(self) -> None:
        with self._cond:
            self._cond.notify_all()

    def wait_due(self, exiting: Any) -> bool:
        """The reconnect's wait: until an attempt is due (True) or `exiting()`
        (False). Woken by a failure, a registration and a stop."""
        with self._cond:
            while not exiting():
                if self.due is not None:
                    left = self.due - self.now()
                    if left <= 0:
                        self.due = None
                        return True
                    self._cond.wait(left)
                else:
                    self._cond.wait()
            return False

    def wait_ready(self, linked: Any, wait_s: float) -> bool:
        """His call's wait on the route's own readiness: until `linked()`, or
        until the wait cannot help (the next attempt is beyond it). Never
        longer than `wait_s`."""
        deadline = self.now() + max(0.0, float(wait_s))
        with self._cond:
            while not linked():
                now = self.now()
                left = deadline - now
                if left <= 0:
                    return False
                if self.due is not None and self.due - now > left:
                    return False
                self._cond.wait(left)
            return True


_PACED: dict[type, type] = {}


def paced_api_class(base: Any) -> Any:
    """BRIEF 609: `base` (`roonapi.RoonApi`) with its reconnect paced by the
    outage's pressure, started with the first socket, and its registration
    heard. A class without the library's shape (a test's double) is returned
    as it is."""
    if not isinstance(base, type) or getattr(base, "_hexapod_paced", False):
        return base
    if not all(callable(getattr(base, name, None)) for name in
               ("_server_setup", "_socket_watcher", "_server_registered")):
        return base
    paced = _PACED.get(base)
    if paced is not None:
        return paced

    class PacedRoonApi(base):  # type: ignore[valid-type,misc]
        """`roonapi.RoonApi`, reconnecting by pressure. Brief 609."""

        _hexapod_paced = True

        def _hexapod_outage_for(self, host: Any, port: Any) -> RoonOutage:
            outage = self.__dict__.get("_hexapod_outage")
            if outage is None:
                outage = RoonOutage(sanitize_error(f"{host}:{port}"))
                self.__dict__["_hexapod_outage"] = outage
            return outage

        def _server_setup(self, host: Any, port: Any) -> Any:
            outage = self._hexapod_outage_for(host, port)
            got = super()._server_setup(host, port)
            sock = getattr(self, "_roonsocket", None)
            if sock is not None:
                with contextlib.suppress(Exception):
                    sock._hexapod_ended = self._hexapod_ended
                if getattr(sock, "failed_state", False):
                    self._hexapod_ended(sock)  # it ended before it was heard
            if not self.__dict__.get("_hexapod_watching"):
                #: THE RECONNECT STARTS WITH THE FIRST SOCKET, not after the
                #: blocking registration the way the library's does, so a
                #: first socket that meets a 503 is retried.
                self.__dict__["_hexapod_watching"] = True
                threading.Thread(target=self._hexapod_watch, args=(outage,),
                                 name="roon-reconnect", daemon=True).start()
            return got

        def _socket_watcher(self) -> None:
            """The library's fixed 21 s reconnect: ours runs instead."""
            return None

        def _server_registered(self, reginfo: Any) -> Any:
            got = super()._server_registered(reginfo)
            self._hexapod_outage_for(self._host, self._port).ready()
            return got

        def _hexapod_ended(self, sock: Any) -> None:
            if sock is not getattr(self, "_roonsocket", None) or self._exit:
                return
            if getattr(sock, "_hexapod_ended_seen", False):
                return
            with contextlib.suppress(Exception):
                sock._hexapod_ended_seen = True
            why = str(getattr(sock, "_hexapod_why", "") or "") or CLOSED_WHY
            self._hexapod_outage_for(self._host, self._port).failed(why)

        def _hexapod_watch(self, outage: RoonOutage) -> None:
            while outage.wait_due(lambda: bool(self._exit)):
                if self._exit:
                    return
                try:
                    self._server_setup(self._host, self._port)
                except Exception as exc:  # noqa: BLE001 - the next attempt is due
                    outage.failed(sanitize_error(f"{type(exc).__name__}: {exc}"))

        def _hexapod_wake(self) -> None:
            outage = self.__dict__.get("_hexapod_outage")
            if outage is not None:
                outage.wake()

        def stop(self) -> Any:
            try:
                return super().stop()
            finally:
                self._hexapod_wake()

    PacedRoonApi.__name__ = PacedRoonApi.__qualname__ = f"Paced{base.__name__}"
    _PACED[base] = PacedRoonApi
    return PacedRoonApi


def outage_of(api: Any) -> RoonOutage | None:
    """The client's outage, or None (a double, or not built by us)."""
    got = getattr(api, "__dict__", {}).get("_hexapod_outage") if api is not None else None
    return got if isinstance(got, RoonOutage) else None


#: `roonapi`'s per-cycle lines, which an outage repeated once per reconnect.
_LIBRARY_LINES = frozenset({
    "Session unexpectedly disconnected!",
    "Socket connection lost! Will try to reconnect in 20s",
    "Connection is not (yet) ready!",
    "socket is not yet ready",
})


class LibraryLines(logging.Filter):
    """BRIEF 609: `roonapi`'s and `websocket`'s per-reconnect WARNING and
    ERROR lines are INFO: the outage itself says its one WARNING
    (`RoonOutage`). A `websocket` line is touched only on a Roon socket's own
    thread; every other user of that library keeps its levels."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.levelno < logging.WARNING or record.levelno >= logging.CRITICAL:
            return True
        if record.name == "websocket":
            ours = getattr(threading.current_thread(), "_hexapod_keepalive_safe", False)
        else:
            ours = str(record.msg) in _LIBRARY_LINES
        if ours:
            record.levelno, record.levelname = logging.INFO, "INFO"
        return True


LIBRARY_LINES = LibraryLines()


def quiet_library_lines() -> None:
    """Install `LIBRARY_LINES` on the two loggers. Idempotent."""
    for name in ("roonapi", "websocket"):
        logger = logging.getLogger(name)
        if LIBRARY_LINES not in logger.filters:
            logger.addFilter(LIBRARY_LINES)


class LinkError(RuntimeError):
    """The link is not linked, and which of the other two it is."""

    def __init__(self, state: str, why: str, *, silent: bool = False) -> None:
        super().__init__(f"{state}: {why}")
        self.state, self.why, self.silent = state, why, silent


def zone_row(zone: Mapping[str, Any]) -> dict[str, str]:
    """One `roonapi` zone in the `{zone, state, title, artist}` shape."""
    now = (zone.get("now_playing") or {}).get("three_line") or {}
    return {
        "zone": str(zone.get("display_name") or ""),
        "state": str(zone.get("state") or ""),
        "title": str(now.get("line1") or ""),
        "artist": str(now.get("line2") or ""),
    }


def _reading(row: Mapping[str, str], zone: str) -> dict[str, Any]:
    return {"state": row["state"], "title": row["title"], "artist": row["artist"],
            "album": "", "zone": zone}


class MusicLink:
    """What the scrobbler's source last learned of the link, and who listens.

    One transition is one log line: lost once, regained once, and a link that
    stays down for a day says nothing more. Thread-safe: the zone events
    arrive on the client's socket thread.
    """

    def __init__(self, zone: str, *, clock: Any = None) -> None:
        self.zone = zone or ZONE_DEFAULT
        self._clock = clock or time.time
        self._lock = threading.Lock()
        self.state: str | None = None
        self.why = ""
        self.since: float | None = None
        self._lost_at: float | None = None
        self._listeners: list[Any] = []
        self._watched: Any = None
        self.events = 0

    def note(self, state: str, why: str = "") -> None:
        at = self._clock()
        with self._lock:
            before = self.state
            if state == before and why == self.why:
                return
            self.state, self.why = state, why
            if state != before:
                self.since = at
            lost_at = self._lost_at
            if state != LINK_LINKED and before == LINK_LINKED:
                self._lost_at = at
            elif state == LINK_LINKED:
                self._lost_at = None
        if state == before:
            return
        #: BRIEF 609: a socket that is down is the client's outage, which
        #: says its own one WARNING by pressure (`RoonOutage`); the
        #: scrobbler's sight of it is INFO. A silent socket and a refusal to
        #: register are this reader's own finding and stay WARNING.
        say = (log.warning if state == LINK_UNAUTHORISED or why == SILENT_WHY
               else log.info)
        if state != LINK_LINKED and before == LINK_LINKED:
            say("roon: lost the core (%s: %s)", state, why)
        elif state == LINK_LINKED and lost_at is not None:
            log.info("roon: regained the core after %.0f s", at - lost_at)
        elif state != LINK_LINKED and before is None:
            say("roon: the music link reads %s (%s)", state, why)

    def reading(self) -> dict[str, Any]:
        with self._lock:
            return {"state": self.state or LINK_UNLINKED,
                    "why": self.why if self.state else NOT_READ_WHY,
                    "since": self.since, "events": self.events}

    def listen(self, fn: Any) -> None:
        with self._lock:
            if fn not in self._listeners:
                self._listeners.append(fn)

    def watch(self, adapter: Any) -> None:
        """Hear `adapter`'s zone changes. Idempotent per adapter."""
        with self._lock:
            if adapter is self._watched:
                return
            self._watched = adapter
        hook = getattr(adapter, "listen", None)
        if callable(hook):
            hook(self._changed)

    def _changed(self, adapter: Any) -> None:
        if adapter is not self._watched:
            return  # a client this source has already given up
        cached = getattr(adapter, "cached_now_playing", None)
        if not callable(cached):
            return
        try:
            reading = cached(self.zone)
        except Exception:  # noqa: BLE001 - an event never kills the socket thread
            log.debug("roon: a zone event could not be read", exc_info=True)
            return
        if reading is None:
            return
        with self._lock:
            self.events += 1
            listeners = list(self._listeners)
        self.note(LINK_LINKED)
        for fn in listeners:
            try:
                fn(reading)
            except Exception:  # noqa: BLE001 - one listener is not the link
                log.warning("roon: a zone listener failed", exc_info=True)


class RoonAdapter:
    """THE ONE SEAM over `roonapi`, so every test fakes this and not a library.

    A test that fakes `roonapi` itself would be asserting our idea of someone
    else's package -- the hand-written-stub fault at a dependency boundary.
    Everything above this class is ours and is driven for real in the tests;
    everything below it is one small surface that the pairing script exercises
    against the live core.

    Not constructed until something needs it: importing `roonapi` costs
    nothing when the core is absent, and an unpaired or unreachable core
    registers no family at all.
    """

    def __init__(self, host: str, port: int, token: str | None,
                 *, api: Any = None, api_class: Any = None,
                 register_wait_s: float | None = None) -> None:
        self.host, self.port, self._token = host, port, token
        self._api = api
        #: BRIEF 510: the class to build (the library's by default, resolved
        #: at connect), the registration wait, and the one construction in
        #: flight. `_pending` is the instance whose `__init__` is still
        #: blocked on the core registering us; it is never built twice.
        self._api_class = api_class
        self._register_wait_s = register_wait_s
        self._connect_lock = threading.Lock()
        self._pending: Any = None
        self._pending_done: threading.Event | None = None
        self._pending_error: BaseException | None = None
        #: The core did not answer the last zone read on an open socket.
        self._silent = False
        #: Zone-change listeners (`MusicLink.watch`), called with this adapter.
        self._listeners: list[Any] = []
        #: Times the subscription's cache was seen behind the core's answer.
        self.stale_reads = 0
        #: 292: whether `close()` may stop this client. An injected `api` is
        #: the caller's, and reaching into it would be a repair acting
        #: outside its own object.
        self._owned = False
        #: zone id -> the generation of the last search issued for it.
        self._search_gen: dict[str, int] = {}
        #: 293: zone NAME -> what was fired into it and never confirmed.
        #: Keyed by the name the tools resolve and pass, because that is the
        #: key `now_playing` -- the read that clears it -- is given too, and
        #: two spellings of one key is how a latch gets set and never
        #: cleared. Empty is the ordinary state; a present entry is a refusal.
        self._unconfirmed: dict[str, str] = {}

    def connect(self, wait_s: float | None = None) -> Any:
        """The live client, built once. Raises if the library is absent.

        BRIEF 609: `wait_s` bounds the wait for a construction still under way
        (default `REGISTER_WAIT_S`); a construction whose outage has its next
        attempt beyond that wait is refused at once, because waiting cannot
        help -- that is how a poll of a route that is down costs nothing.

        TASK 222: the keepalive fix is installed BEFORE `RoonApi` is
        constructed, because `RoonApi.__init__` reaches `_server_setup` and
        builds the first socket on the way through -- installing after would
        leave the first connection on the unpatched class until its first
        reconnect, which is a fix that works only once it has already failed.
        """
        if self._api is not None:
            return self._api
        with self._connect_lock:
            if self._api is not None:
                return self._api
            if self._pending is None:
                cls = self._api_class
                if cls is None:
                    from roonapi import RoonApi as cls  # type: ignore[no-redef]

                install_keepalive_fix()
                #: BRIEF 609: the library's class with its reconnect paced by
                #: pressure and started with the first socket.
                cls = paced_api_class(cls)
                #: BRIEF 510: THE INSTANCE BEFORE ITS `__init__`, so that while
                #: the library blocks waiting for the core to register us its
                #: socket can be read (`link`) and stopped (`close`). Built on
                #: its own thread, once: a second call waits on the same one.
                api = cls.__new__(cls)
                done = threading.Event()
                self._pending, self._pending_done = api, done
                self._pending_error = None
                threading.Thread(target=self._construct, args=(cls, api, done),
                                 name="roon-connect", daemon=True).start()
            api, done = self._pending, self._pending_done
        wait = (wait_s if wait_s is not None else self._register_wait_s
                if self._register_wait_s is not None else REGISTER_WAIT_S)
        outage = outage_of(api)
        if outage is not None and outage.down() and outage.retry_in() > float(wait):
            raise LinkError(LINK_UNLINKED, outage.why)
        if done is None or not done.wait(float(wait)):
            state, why = self._pending_link(api)
            raise LinkError(state, why)
        with self._connect_lock:
            if self._pending is api:
                self._pending, self._pending_done = None, None
                error, self._pending_error = self._pending_error, None
                if error is not None:
                    raise error
                self._api = api
                self._owned = True
                #: 292: the detector's proof that its subject exists. A
                #: client that connected is the only thing that can flap.
                #: Counted HERE and not at `RoonAdapter.__init__`: building
                #: an adapter opens no socket.
                with contextlib.suppress(Exception):
                    SOCKET_WATCH.note_client()
                #: BRIEF 510: HEAR THE ZONE. The callback list is the
                #: library's CLASS attribute (`RoonApi._state_callbacks`), so
                #: it outlives this client; `_on_state` answers nothing once
                #: this adapter is closed.
                register = getattr(api, "register_state_callback", None)
                if callable(register):
                    with contextlib.suppress(Exception):
                        register(self._on_state, event_filter="zones_changed")
        if self._api is None:
            raise LinkError(LINK_UNLINKED, "the client was closed while it connected")
        return self._api

    def _construct(self, cls: Any, api: Any, done: threading.Event) -> None:
        try:
            cls.__init__(api, EXTENSION_INFO, self._token, self.host, self.port,
                         blocking_init=True)
        except BaseException as exc:  # noqa: BLE001 - handed to the caller
            self._pending_error = exc
        finally:
            done.set()

    @staticmethod
    def _pending_link(api: Any) -> tuple[str, str]:
        """A construction still blocked: refused, or not answering."""
        outage = outage_of(api)
        if outage is not None and outage.down():
            return LINK_UNLINKED, outage.why  # BRIEF 609: coming up, or away
        sock = getattr(api, "_roonsocket", None)
        if sock is not None and getattr(sock, "connected", False):
            return LINK_UNAUTHORISED, UNREGISTERED_WHY
        return LINK_UNLINKED, NOT_CONNECTED_WHY

    # ----------------------------------------------------- 510: the link

    def link(self) -> dict[str, str]:
        """`{state, why}`: linked, unlinked or unauthorised. No network."""
        if not self._token:
            return {"state": LINK_UNAUTHORISED, "why": NO_TOKEN_WHY}
        api = self._api
        if api is None:
            pending = self._pending
            if pending is None:
                return {"state": LINK_UNLINKED, "why": "no client has connected yet"}
            state, why = self._pending_link(pending)
            return {"state": state, "why": why}
        if self._silent:
            return {"state": LINK_UNLINKED, "why": SILENT_WHY}
        outage = outage_of(api)
        if outage is not None and outage.down():
            #: BRIEF 609: the socket ended and the paced reconnect has not
            #: been registered again: unlinked, and why (a 503 says coming up).
            return {"state": LINK_UNLINKED, "why": outage.why}
        sock = getattr(api, "_roonsocket", None)
        connected = getattr(sock, "connected", True) if sock is not None else True
        if not connected:
            return {"state": LINK_UNLINKED, "why": CLOSED_WHY}
        if not getattr(api, "ready", True):
            #: Connected and not registered: after a reconnect the core
            #: refused the extension again.
            return {"state": LINK_UNAUTHORISED, "why": UNREGISTERED_WHY}
        return {"state": LINK_LINKED, "why": ""}

    def wait_ready(self, wait_s: float = REGISTER_WAIT_S) -> dict[str, str]:
        """BRIEF 609: the link, after waiting on the route's own readiness.

        His call waits here for a client that is coming up -- built, or
        reconnecting after a 503 -- to be registered, for at most `wait_s`,
        and not at all when the outage's next attempt is beyond that (waiting
        would only delay the reply that tells him). The brain's own calls pass
        0: a route that is down is not waited on. Raises what `connect` raises
        but `LinkError`. An injected client (a test's, the pairing script's)
        is its injector's to ready, as it is theirs to stop (`close`)."""
        if self._api is not None and not self._owned:
            return {"state": LINK_LINKED, "why": ""}
        if not self._token:
            return self.link()
        deadline = time.monotonic() + max(0.0, float(wait_s))
        with contextlib.suppress(LinkError):
            self.connect(wait_s)
        state = self.link()
        if state["state"] == LINK_LINKED or self._api is None:
            return state
        outage = outage_of(self._api)
        if outage is not None:
            outage.wait_ready(lambda: self.link()["state"] == LINK_LINKED,
                              max(0.0, deadline - time.monotonic()))
        return self.link()

    def listen(self, fn: Any) -> None:
        if fn not in self._listeners:
            self._listeners.append(fn)

    def _on_state(self, event: str, changed_ids: Any = None) -> None:
        """The library's zone callback, on its socket thread."""
        del event, changed_ids
        if self._api is None:
            return
        for fn in list(self._listeners):
            try:
                fn(self)
            except Exception:  # noqa: BLE001 - never the socket thread's death
                log.warning("roon: a zone listener failed", exc_info=True)

    def ask_zones(self) -> list[dict[str, str]]:
        """THE CORE'S OWN ZONE STATE, ASKED. Raises `LinkError` when unlinked.

        `RoonApi._get_zones` is the library's `transport/get_zones` request;
        it returns None when the core does not answer, which on an open
        socket is the silence a cached read would never notice. A client
        without it (a double of `RoonApi` built before 510) is read from
        its cache.
        """
        api = self.connect()
        state = self.link()
        if state["state"] != LINK_LINKED:
            raise LinkError(state["state"], state["why"])
        ask = getattr(api, "_get_zones", None)
        if not callable(ask):
            return self.zones()
        fresh = ask()
        if not fresh:
            self._silent = True
            raise LinkError(LINK_UNLINKED, SILENT_WHY, silent=True)
        self._silent = False
        rows = [zone_row(z) for z in fresh.values()]
        cached = {r["zone"]: r for r in self.zones()}
        for row in rows:
            seen = cached.get(row["zone"])
            if row["state"] == "playing" and (
                    seen is None or seen["state"] != "playing"
                    or seen["title"] != row["title"]):
                #: The core plays and the subscription says otherwise: the
                #: event path is behind. Counted; the source rebuilds.
                self.stale_reads += 1
        return rows

    def ask_now_playing(self, zone: str) -> dict[str, Any] | None:
        """`now_playing`, from the core's answer rather than the cache."""
        for row in self.ask_zones():
            if row["zone"] == zone:
                return _reading(row, zone)
        return None

    def cached_now_playing(self, zone: str) -> dict[str, Any] | None:
        """The subscription's view of `zone`, for a zone event. No network,
        and no latch: this is not the look `now_playing` is."""
        api = self._api
        if api is None:
            return None
        rows = [zone_row(z) for z in list((api.zones or {}).values())]
        if zone == ZONE_ANY:
            rows = [r for r in rows if r["state"] == "playing"][:1]
            if not rows:
                return None
            return _reading(rows[0], rows[0]["zone"])
        for row in rows:
            if row["zone"] == zone:
                return _reading(row, zone)
        return None

    def close(self) -> bool:
        """Stop this adapter's client and drop it. Task 292. Idempotent.

        **THE WHOLE POINT OF THE TASK IS IN THIS METHOD.**
        `roonapi.RoonApi.__init__` starts a `_socket_watcher` daemon thread
        and `RoonApi.stop()` is the only thing that ever ends it: `stop()`
        sets `_exit` and closes the socket, and the watcher's own loop tests
        `_exit` every second, so the thread is gone inside its 21 s sleep.
        An adapter released without this call keeps reconnecting for the life
        of the process, which is the leak 292 exists to remove -- and a
        REBUILD that skips it is the same leak one client further along.

        Returns True when a live client was stopped. False means there was
        nothing to stop (never connected, or already closed) or that the
        client refused -- both are logged, and neither is worth an exception
        on a path whose caller is a repair.
        """
        api, self._api = self._api, None
        owned, self._owned = getattr(self, "_owned", False), False
        if api is None:
            #: BRIEF 510: a construction still blocked on registration is
            #: ours too, and stopping it is what ends its wait.
            with self._connect_lock:
                pending, self._pending = self._pending, None
                self._pending_done = None
            if pending is None:
                return False
            api, owned = pending, True
        if not owned:
            #: An injected client belongs to its injector (a test, the pairing
            #: script). Dropping the reference is this adapter's whole claim
            #: on it; stopping it would reach outside this object.
            return False
        stop = getattr(api, "stop", None)
        if not callable(stop):
            log.warning("roon: the client has no stop(); its socket thread "
                        "cannot be reaped (roonapi's shape has changed)")
            return False
        try:
            #: BRIEF 393: the library's `stop()` ends in `WebSocket.close()`,
            #: which waits up to 3 s for the core's close frame -- and the
            #: frame is read by the socket's own `run_forever` thread, so the
            #: wait is always the whole 3 s, on whatever thread called this.
            #: At shutdown that thread is the brain's event loop. The close
            #: below is the same stop without that wait; `stop()` is the
            #: fallback for a client whose shape this does not recognise.
            if not stop_without_close_wait(api):
                stop()
        except Exception as exc:  # noqa: BLE001 - a repair never raises
            log.warning("roon: closing the client failed (%s: %s); its socket "
                        "thread may still be reconnecting",
                        type(exc).__name__, exc)
            return False
        return True

    def zones(self) -> list[dict[str, Any]]:
        api = self.connect()
        return [zone_row(zone) for zone in list((api.zones or {}).values())]

    def zone_names(self) -> list[str]:
        return [z["zone"] for z in self.zones() if z["zone"]]

    def now_playing(self, zone: str) -> dict[str, Any] | None:
        """What the zone is doing, off the client's zone subscription.

        **IT IS ALSO THE DISCRIMINATOR FOR AN UNCONFIRMED PLAY (293), AND
        THAT IS WHY IT CLEARS THE LATCH.** After an action the core did not
        answer, a play into this zone refuses until something looks; this is
        the look. It is cleared whether or not the zone says it is playing,
        because the latch's job is to force the look, not to grade it -- the
        subscription can lag the core, so the answer here is evidence and not
        a verdict, and the person in the room is the ground truth.
        """
        self._unconfirmed.pop(zone, None)
        for row in self.zones():
            if row["zone"] == zone:
                return {"state": row["state"], "title": row["title"],
                        "artist": row["artist"], "album": "", "zone": zone}
        return None

    #: ====================================================================
    #: TASK 221: SEARCH AND PLAY, AGAINST THE SURFACE THE INSTALLED LIBRARY
    #: ACTUALLY HAS.
    #:
    #: The pre-221 pair could not have worked and was never driven:
    #: `search` called `api.search_media(...)`, which `roonapi` 0.1.6 does not
    #: define (41 public members on `RoonApi`, enumerated), so every call
    #: raised `AttributeError` and `_refusal` reported it; and `play` handed
    #: `play_media` the list `[kind, query]` where that method wants a real
    #: browse path from the root (`["Library", "Artists", "Neil Young",
    #: "Harvest"]`, its own docstring). Both shipped because every test in the
    #: tree faked THIS class and nothing ever faked `RoonApi` -- the
    #: hand-written-stub fault (CLAUDE.md, 2026-09-27) with the stub one level
    #: too high. `tests/rules/test_roon_adapter_against_the_library.py`
    #: GENERATES its fake from the installed class, so a method that does not
    #: exist cannot be called green.
    #: ====================================================================

    def search(self, zone: str, query: str, kind: str, limit: int,
               *, marks: BrowseMarks | None = None) -> list[dict[str, str]]:
        """The core's own search, in the zone named, as `{key, title, subtitle}`.

        **THE ZONE IS RESOLVED BY NAME.** The pre-221 code took
        `next(iter(api.zones))` -- a POSITIONAL pick out of a listing, which is
        the fault CLAUDE.md calls worse than a pattern (2026-09-26, the first
        pid of every listening socket). Which zone a search runs in decides
        which outputs its play actions offer, so an arbitrary one is a silent
        wrong answer, not a convenience.

        **287: EVERY CALL IT MAKES IS READ TWICE BEFORE IT IS GIVEN UP ON**,
        and `marks` is where that record lands. The caller owns the instance
        so two concurrent searches cannot share one.
        """
        marks = BrowseMarks() if marks is None else marks
        api = self.connect()
        zid = self._require_zone(api, zone)
        gen = self._search_gen.get(str(zid), 0) + 1
        self._search_gen[str(zid)] = gen
        #: **286: THE QUERY TRAVELS AS `input`, AND IT USED TO TRAVEL AS
        #: `search_input`, WHICH ROON'S BROWSE REQUEST DOES NOT HAVE.**
        #: node-roon-api-browse's `lib.js` -- the reference `roonapi`'s own
        #: `browse_browse` docstring names -- documents nine `opts` fields and
        #: `input` ("Input from the input box") is the only one that carries a
        #: user string; `count` is a `load` field, not a `browse` one, and is
        #: gone with the misspelling. A core handed an unknown field does not
        #: refuse it, it IGNORES it, so every search Ryan ever made was a
        #: search for the empty string: measured on his own core at 00:32Z on
        #: 2026-10-26, `search_input` answering a one-item `No Results` page in
        #: 100.6 ms -- identical to the search root browsed with no input at
        #: all -- where `input`, one query and 100 ms away, answered with six
        #: real categories over his library (results 286 sections 1.3 to 1.6).
        #: The test double spelled it wrong too, which is why a suite of
        #: nineteen arms was green over it; `GeneratedRoonApi.browse_browse`
        #: now refuses any field outside Roon's documented set.
        opts = {"hierarchy": SEARCH_HIERARCHY, "zone_or_output_id": zid,
                "multi_session_key": str(zid),
                "input": query, "pop_all": True}
        #: **287: THIS CALL'S ANSWER WAS THROWN AWAY AND THAT WAS THE SECOND
        #: FAULT OF 286.** It was `api.browse_browse(opts)`, so a `None` --
        #: the library abandoning its poll -- passed unseen and the
        #: `browse_load` below then read whatever level was still on the
        #: stack: a true figure about a page and a false one about the call
        #: (results 286 section 1.4, where it reported `No Results` over the
        #: previous call's root). The reading is now taken twice and
        #: `None` from both is the timeout it always was.
        if read_twice(api.browse_browse, opts, marks) is None:
            raise BrowseTimeoutError(
                f"the core did not answer the search for {kind!r} in "
                f"{BROWSE_ATTEMPTS} readings ({BROWSE_CEILING_S:g} s); "
                f"roonapi returns None after its poll expires")
        #: 256 step 3b: the PAGE and not just its items, so a core that did
        #: not answer is distinguishable from one that answered emptily.
        categories, answered = self._load_page(
            api, {"hierarchy": SEARCH_HIERARCHY, "zone_or_output_id": zid,
                  "multi_session_key": str(zid), "offset": 0,
                  "count": BROWSE_PAGE}, marks)
        want = SEARCH_CATEGORY[kind]
        chosen = self._category(categories, want)
        #: **AN ABSENT CATEGORY NAMES WHAT THE CORE DID OFFER, rather than
        #: returning an empty list.** Roon's search hierarchy answers with
        #: category headings and the exact titles are the CORE's, not ours;
        #: this box has no core to read them from, so the first live call has
        #: to be able to tell "no matches" from "we asked for a heading that
        #: is not what it is called". An empty list reads identically to both,
        #: which is the convincing-zero fault, and it would be unfalsifiable
        #: afterwards.
        if chosen is None:
            titles = self._titles(categories)
            offered = ", ".join(sorted(titles)) or "(nothing)"
            #: **256 STEP 3b: THREE ANSWERS WHERE THERE WAS ONE, AND THE
            #: ORDER IS THE EVIDENCE.** All three used to raise a bare
            #: `LookupError` and report `reason: library`.
            if not answered:
                raise BrowseTimeoutError(
                    f"the core did not answer the search for {kind!r}; "
                    f"roonapi returns None after its poll expires")
            if any(t.strip().lower() == SEARCH_NO_RESULTS_TITLE for t in titles):
                #: NOT A FAULT, and the message says so in words the robot can
                #: relay: he asked for something his library does not have.
                raise NoResultsError(
                    f"the core found nothing matching that {kind}")
            #: **286: A CATEGORY THE CORE HAS NAMED TO US IS ABSENT BECAUSE IT
            #: HAD NO HITS, NOT BECAUSE WE SPELL IT WRONG** (results 286
            #: section 1.7, written for this step). The search page carries
            #: only categories WITH results, so once `input` landed, asking for
            #: an album the library does not have would have raised
            #: `heading_missing` -- "the core offered no 'Albums' heading" --
            #: which is 256's conflation back again in a new shape and reads to
            #: Ryan as a broken search. The offered list rides along either
            #: way, so neither answer loses the evidence that would correct it.
            #: `titles` must be non-empty: an answered page with NO headings
            #: at all is a shape nothing has explained, and it is neither "his
            #: library has no album" nor "our title is wrong". It keeps 256's
            #: answer unchanged rather than gaining a claim from this step.
            if titles and want in SEARCH_CATEGORY_OBSERVED:
                raise NoResultsError(
                    f"the core's search found nothing under {want!r}; "
                    f"it offered: {offered}")
            raise HeadingMissingError(
                f"the core's search offered no {want!r} heading; it offered: {offered}")
        #: The category heading is a LIST, never an action, so re-reading it
        #: cannot play anything -- see `read_twice`'s last paragraph.
        if read_twice(api.browse_browse,
                      {"hierarchy": SEARCH_HIERARCHY, "zone_or_output_id": zid,
                       "multi_session_key": str(zid), "item_key": chosen},
                      marks) is None:
            raise BrowseTimeoutError(
                f"the core did not answer the browse into {want!r} in "
                f"{BROWSE_ATTEMPTS} readings ({BROWSE_CEILING_S:g} s)")
        #: **290 STEP 3: THE FOURTH SITE OF THE SAME FAULT, FOUND WHILE
        #: FIXING THE THIRD.** This was `self._load(...)`, which drops
        #: `_load_page`'s `answered`, so a core that abandoned the poll on
        #: THIS load -- the one that reads the results themselves -- returned
        #: `[]` and the tool answered `ok: true, results: []`. "We stopped
        #: listening" reported as "your library has nothing", one line below
        #: the three-way split 256 built to stop exactly that. The page above
        #: it was already checked; this one was not.
        rows = self._load_checked(api, zid, count=max(1, int(limit)),
                                  marks=marks,
                                  what=f"the {want!r} results")
        out: list[dict[str, str]] = []
        for item in rows[:max(1, int(limit))]:
            key = item.get("item_key")
            if not key:
                continue
            out.append({"key": f"{SEARCH_HIERARCHY}:{gen}:{key}",
                        "title": str(item.get("title") or ""),
                        "subtitle": str(item.get("subtitle") or "")})
        return out

    def browse_path(self, zone: str, path: Sequence[str],
                    limit: int = BROWSE_LIST_DEFAULT,
                    *, marks: BrowseMarks | None = None,
                    title_filter: str = "", start: int = 0) -> dict[str, Any]:
        """**LOOK, WITHOUT PLAYING.** Task 287, and it is the tool that was missing.

        On 2026-10-26 the robot's `artist` search timed out twice, it said
        "Trying the library path direct instead", and it called `roon_play`
        with `["Library", "Artists", "Ninajirachi"]` -- because `roon_play`
        was the only tool in the tree that WALKS a library path. The core
        refused it and nothing played (results 286 section 3.8, row 1013).
        **It used the play tool as a read tool because it had no read tool**,
        and the only thing between a failed search and his speakers was the
        core's own refusal.

        `path` is the same shape `roon_play` accepts, from the root, and an
        empty path is the root itself. The answer is the titles and subtitles
        at that level, the core's own count for it, and a key per row --
        `browse:<generation>:<item_key>`, which `roon_play` accepts, so
        looking and then playing is two tools and not one.

        **IT CANNOT PLAY, AND THAT IS ENFORCED HERE AND NOT PROMISED.** The
        walk refuses any element whose hint is in `PLAYING_HINTS`
        (`ReadOnlyBrowseError`); it never calls `play_media`,
        `playback_control` or `change_volume_percent`; and the last level is
        LISTED, never entered.

        **IT BUMPS THE SEARCH GENERATION, WHICH LOOKS LIKE A SIDE EFFECT AND
        IS THE SAFE DIRECTION.** The walk sends `pop_all` under this zone's
        `multi_session_key`, so keys handed out before it may no longer
        address what the model was shown. 221's rule is that a key whose
        session was reset is REFUSED rather than browsed, and the failure it
        exists to prevent is music starting that nobody asked for -- so one
        generation counter covers both hierarchies and a look invalidates the
        keys from the search before it. Searching again is free; playing the
        wrong track is not.
        """
        marks = BrowseMarks() if marks is None else marks
        api = self.connect()
        zid = self._require_zone(api, zone)
        gen = self._search_gen.get(str(zid), 0) + 1
        self._search_gen[str(zid)] = gen
        session = str(zid)
        base = {"hierarchy": BROWSE_HIERARCHY, "zone_or_output_id": zid,
                "multi_session_key": session}
        answer = read_twice(api.browse_browse, {**base, "pop_all": True}, marks)
        if answer is None:
            raise BrowseTimeoutError(
                f"the core did not answer the browse root in "
                f"{BROWSE_ATTEMPTS} readings ({BROWSE_CEILING_S:g} s)")
        total = _level_count(answer)
        for element in path:
            found, offered = self._find_on_level(api, base, element, total, marks)
            if found is None:
                raise HeadingMissingError(
                    f"the core's library has nothing called {str(element)!r} "
                    f"at that level; it offered: {offered}")
            hint = str(found.get("hint") or "")
            if hint in PLAYING_HINTS:
                raise ReadOnlyBrowseError(
                    f"{str(element)!r} is a {hint!r}, which would play rather "
                    f"than list; roon_browse does not enter one -- use "
                    f"roon_play with the key beside it if that is the intent")
            answer = read_twice(api.browse_browse,
                                {**base, "item_key": found.get("item_key")}, marks)
            if answer is None:
                raise BrowseTimeoutError(
                    f"the core did not answer the browse into "
                    f"{str(element)!r} in {BROWSE_ATTEMPTS} readings "
                    f"({BROWSE_CEILING_S:g} s)")
            total = _level_count(answer)
        #: **293 STEP 2: `start` AND A TITLE FILTER, BECAUSE 3,000 ARTISTS IS
        #: NOT A PAGE FROM THE TOP.** The scan begins at `start` and pages
        #: against the CORE's own count exactly as `_find_on_level` does --
        #: the bound comes from the data, never from a number chosen here --
        #: and it stops as soon as `limit` rows have matched. `scanned` and
        #: `more` ride on the answer so a filter that ran out of scan before
        #: it ran out of level cannot read as "that is all there is", which
        #: is the same fault `count`/`shown` was split to prevent.
        want = str(title_filter).strip().lower()
        began = max(0, int(start))
        offset = began
        pages = 1 if total is None else max(
            1, (max(0, int(total)) - began + BROWSE_PAGE - 1) // BROWSE_PAGE)
        rows: list[dict[str, str]] = []
        scanned = 0
        more = False
        for _ in range(pages):
            items, answered = self._load_page(
                api, {**base, "offset": offset, "count": BROWSE_PAGE}, marks)
            if not answered:
                raise BrowseTimeoutError(
                    f"the core did not answer the listing of that level in "
                    f"{BROWSE_ATTEMPTS} readings ({BROWSE_CEILING_S:g} s)")
            for item in items:
                scanned += 1
                key = item.get("item_key")
                title = str(item.get("title") or "")
                if not key or (want and want not in title.lower()):
                    continue
                if len(rows) >= max(1, int(limit)):
                    more = True
                    break
                rows.append({"key": f"{BROWSE_HIERARCHY}:{gen}:{key}",
                             "title": title,
                             "subtitle": str(item.get("subtitle") or ""),
                             "hint": str(item.get("hint") or "")})
            if more or len(items) < BROWSE_PAGE:
                break
            offset += BROWSE_PAGE
            #: Only a FILTER has a reason to read a second page: without one
            #: the first `limit` rows of the level are the answer and a
            #: second `browse_load` is a round trip for nothing.
            if not want:
                more = more or scanned < (total or scanned)
                break
        #: **`count` IS THE CORE'S, `shown` IS OURS, AND THEY ARE NOT ONE
        #: NUMBER.** "20" beside a level of 4,312 artists and "20" beside a
        #: level of 20 read identically if only one is published, and the
        #: model would answer "that is all of them" for the first.
        return {"path": [str(x) for x in path],
                #: `scanned` and not the last page's length: with a filter
                #: the walk may have read several pages, and the count of
                #: the level is not the count of the page it stopped on.
                "count": scanned if total is None else total,
                "count_from": "us" if total is None else "core",
                "shown": len(rows), "items": rows,
                "start": began, "filter": str(title_filter),
                "scanned": scanned, "more": more}

    @classmethod
    def _find_on_level(cls, api: Any, base: Mapping[str, Any], element: Any,
                       total: int | None,
                       marks: BrowseMarks) -> tuple[Mapping[str, Any] | None, str]:
        """The item on the CURRENT level whose title is `element`, paging.

        **IT PAGES BECAUSE `play_media` PAGES** (`roonapi/roonapi.py`
        `play_media`, which walks `PAGE_SIZE` at a time against the level's
        own `list.count`). A read tool that found fewer paths than the play
        tool would send the model straight back to `roon_play`, which is the
        defect 287 exists to close.

        **THE BOUND COMES FROM THE DATA, NOT FROM A NUMBER CHOSEN HERE**: the
        core's own count for the level decides how many pages there can be,
        and a short page ends the walk whatever the count said. A level whose
        count the core withheld is read once -- there is no ground for a
        second request and a guess would be an unbounded loop.

        Returns the item (or None) and the titles it saw, bounded for
        readability by `BROWSE_OFFERED_MAX`.
        """
        wanted = str(element).strip().lower()
        seen: list[str] = []
        offset = 0
        pages = 1 if total is None else max(
            1, (int(total) + BROWSE_PAGE - 1) // BROWSE_PAGE)
        for _ in range(pages):
            items, answered = cls._load_page(
                api, {**base, "offset": offset, "count": BROWSE_PAGE}, marks)
            if not answered:
                raise BrowseTimeoutError(
                    f"the core did not answer the level holding "
                    f"{str(element)!r} in {BROWSE_ATTEMPTS} readings "
                    f"({BROWSE_CEILING_S:g} s)")
            for item in items:
                title = str(item.get("title") or "")
                seen.append(title)
                if title.strip().lower() == wanted:
                    return item, cls._offered(seen)
            if len(items) < BROWSE_PAGE:
                break
            offset += BROWSE_PAGE
        return None, cls._offered(seen)

    @staticmethod
    def _offered(titles: Sequence[str]) -> str:
        """What the level did hold, bounded, with the remainder COUNTED.

        "(nothing)" and "the first twenty of 4,312" are different evidence
        and the sentence has to say which it is, or a reader corrects a path
        against a list that was silently truncated.
        """
        named = [t for t in titles if t][:BROWSE_OFFERED_MAX]
        if not named:
            return "(nothing)"
        rest = len([t for t in titles if t]) - len(named)
        return ", ".join(named) + (f", and {rest} more" if rest > 0 else "")

    def _check_latch(self, zone: str) -> None:
        """Refuse a play into a zone holding an unconfirmed one. 293."""
        held = self._unconfirmed.get(zone)
        if held:
            raise PlayUnconfirmedError(
                f"{held!r} was already sent to {zone!r} and the core did not "
                f"answer it; {UNCONFIRMED_LINE}. Read what the zone is "
                f"playing before sending another")

    def _fire(self, zone: str, api: Any, opts: Mapping[str, Any],
              item: Mapping[str, Any], what: str) -> str:
        """Fire one action and record an unconfirmed one against the zone."""
        state = fire_action(api.browse_browse,
                            {**opts, "item_key": item.get("item_key")})
        if state == ACTION_UNCONFIRMED:
            self._unconfirmed[zone] = what
        else:
            self._unconfirmed.pop(zone, None)
        return state

    def walk_to_actions(self, api: Any, opts: Mapping[str, Any],
                        zid: Any, hierarchy: str, title: str,
                        marks: BrowseMarks) -> list[dict[str, Any]]:
        """Descend from a search result to the level that holds its actions.

        **EVERY CALL HERE IS A READ AND EVERY ONE IS READ TWICE** (287): a
        browse into a `list` or an `action_list` navigates and a `browse_load`
        is a pure read of the level the session already stands on, so
        re-issuing either cannot start anything. No item whose hint is
        `action` is browsed in this method at all -- it RETURNS them and
        `fire_action` is the only thing that takes one, once.

        **THE DESCENT RULE IS THE MEASURED SHAPE AND NOT A DEPTH.** Results
        290 section 2.7: entering a search result gives a one-item level that
        REPEATS the item entered, and entering the repeat gives the actions.
        So this descends while the level is that repeat -- one item, the
        title it just entered -- or into the one item a level hints
        `action_list`, and stops the moment the page is neither. A page of
        any other shape is `action_missing` carrying every title and hint it
        did offer, which puts the unread page on the `tool_call` row rather
        than guessing which of its items to enter. Entering the wrong one
        would play a track when he asked for an album, which is music nobody
        asked for.

        **293'S ALBUM LEG: AN `action_list` WITH SIBLINGS IS AN ENTRY.** The
        rule here was "a level of exactly one item", and results 293's 11.4a
        part measured what that cost on Ryan's own core: his `Neil Young`
        page answered `Play Artist` (hint `action_list`) plus 19 siblings
        hint `list`, 20 by the core's own `list.count`, so the action list
        this method wanted was named by the core, sat at index 0 of its
        answer, and was unreachable for having company. The HINT identifies
        it, so there is no choosing and no position here; two of them is an
        ambiguity and refuses. It is also the album's descent -- row 1190
        played `Harvest` through `play_key`, whose walk enters an
        `action_list` without counting the level -- which is why 293's
        correction of 04:28Z names this leg "the same descent `play_key`
        makes".
        """
        seen = str(title)
        for _ in range(PLAY_DESCENT_MAX):
            answer = read_twice(api.browse_browse, opts, marks)
            if answer is None:
                raise BrowseTimeoutError(
                    f"the core did not answer the browse into {seen!r} in "
                    f"{BROWSE_ATTEMPTS} readings ({BROWSE_CEILING_S:g} s)")
            items = self._load_checked(
                api, zid, hierarchy=hierarchy,
                item_key=opts.get("item_key"), session=str(zid), marks=marks,
                what=seen)
            actions = [i for i in items
                       if str(i.get("hint") or "") == "action"]
            if actions:
                #: **THE LEVEL GOES ON THE ROW WHEN IT PLAYS, NOT ONLY WHEN
                #: IT REFUSES** (293's correction of 04:28Z; results 293's
                #: 11.5 part). Row 1190 played the album `Harvest` and left
                #: no trace of what its action level held, so the album's
                #: titles are unrecorded today for that reason alone -- a
                #: page that only appears in a refusal cannot answer what an
                #: album offers on the day one plays. `play_key` has
                #: recorded it since 293 part 3 and this is the same fact on
                #: the one-call path, from the first live play.
                marks.note_offered(actions)
                marks.offered_count = _level_count(answer)
                return actions
            #: **AN `action_list` THE CORE NAMED IS AN ENTRY AND NOT A
            #: GUESS** (results 293's 11.4a part, item 2, row 1188). The
            #: rule here was "a level of exactly one item", and Ryan's
            #: `Neil Young` page is `Play Artist` (hint `action_list`) with
            #: 19 siblings hint `list`, 20 by the core's own count -- so the
            #: action list the walk wanted was sitting on the level, named
            #: by the core, and was unreachable because it had company.
            #: Entering it is still a read: there is no CHOOSING, the hint
            #: picks it out and two of them is an ambiguity this refuses
            #: rather than resolving by position. That is also the album's
            #: descent, which is why this leg is `play_key`'s walk: row
            #: 1190 reached an album's actions through exactly this shape.
            entries = [i for i in items
                       if str(i.get("hint") or "") == "action_list"]
            only = entries[0] if len(entries) == 1 else None
            if only is None and len(items) == 1:
                #: The measured repeat (results 290 section 2.7): entering a
                #: result gives a one-item level that REPEATS it. Kept as
                #: its own case, because a repeat carries no `action_list`
                #: hint to be found by -- an album's repeat is hint `list`.
                head = items[0]
                if (str(head.get("title") or "").strip().lower()
                        == seen.strip().lower()):
                    only = head
            if only is None:
                marks.note_offered(items)
                marks.offered_count = _level_count(answer)
                raise ActionMissingError(
                    f"the core offered no actions under {seen!r}: "
                    f"{self._shape(items)}")
            opts = {**opts, "item_key": only.get("item_key")}
            seen = str(only.get("title") or seen)
        raise ActionMissingError(
            f"the core kept handing back {seen!r} for {PLAY_DESCENT_MAX} "
            f"descents without offering an action")

    @staticmethod
    def _choose_action(actions: Sequence[Mapping[str, Any]],
                       wanted: str) -> Mapping[str, Any] | None:
        """The action whose TITLE is `wanted`, or `None`. **NEVER BY POSITION.**

        **ONE CHOOSER FOR BOTH PLAY PATHS, BECAUSE TWO WAS THE BUG.** 293's
        `play_music` matched by title from the first line; `play_key` ended
        on `items[0]` and fired whatever the core happened to list first. On
        2026-10-29 Ryan asked for an album, `roon_play_music` refused it
        truthfully, the model fell back to `roon_play` by key, and the level
        it reached led with `Shuffle` -- so the robot shuffled his album and
        reported success (293's amendment, his turn r2807ffffddba). Position
        is the same fault 221 took out of the zone pick, one level down, and
        a positional pick is green on every page whose first row happens to
        be right.

        **AND A MISS IS A REFUSAL, NOT THE NEXT BEST TITLE.** `Start Radio`
        and `Queue` are known titles and neither is "play this": substituting
        one is the same guess that produced the shuffle, made politely. The
        caller raises `ActionMissingError` with the page attached.
        """
        want = str(wanted).strip().lower()
        return next((a for a in actions
                     if str(a.get("title") or "").strip().lower() == want),
                    None)

    @classmethod
    def _choose_action_preferred(
            cls, actions: Sequence[Mapping[str, Any]],
    ) -> Mapping[str, Any] | None:
        """The first `PLAY_ACTION_PREFERENCE` title the level offers. 293.

        **THE ORDER IS THE PREFERENCE'S, NEVER THE PAGE'S.** `play_key` has
        no `action` argument -- Ryan picked an item, not a verb -- so this is
        where "play it" becomes a title. It walks the preference and asks the
        page for each in turn, so a core that lists `Shuffle` before
        `Play Now` still plays now; reading the page in ITS order is the
        positional pick wearing a loop.
        """
        for title in PLAY_ACTION_PREFERENCE:
            found = cls._choose_action(actions, title)
            if found is not None:
                return found
        return None

    @staticmethod
    def _shape(items: Sequence[Mapping[str, Any]]) -> str:
        """A level's titles WITH their hints, bounded, remainder counted.

        `_offered` drops the hint, and the hint is the whole question here
        (results 290 section 2.7: the hint is a property of the category, so
        43 of 43 albums are `list` and 43 of 43 tracks are `action_list`).
        A refusal that names titles without hints cannot be read back into
        the shape of the page.
        """
        named = [f"{str(i.get('title') or '')!r} (hint "
                 f"{str(i.get('hint') or '')!r})" for i in items]
        if not named:
            return "(nothing)"
        rest = len(named) - BROWSE_OFFERED_MAX
        return ", ".join(named[:BROWSE_OFFERED_MAX]) + (
            f", and {rest} more" if rest > 0 else "")

    def play_music(self, zone: str, query: str, kind: str,
                   action: str = ACTION_PLAY_NOW,
                   *, marks: BrowseMarks | None = None, shuffle: bool = False,
                   history: Sequence[Mapping[str, Any]] = ()) -> dict[str, Any]:
        """**SEARCH, DESCEND AND ACT, IN ONE CALL AND ONE BROWSE SESSION.** 293.

        RRRobot's skill did this (`roon play "<zone>" "<query>" --type album
        --action "Play Now"`) and 221's redesign put the loop in the MODEL
        instead: search, read, descend, act, four tool calls that can each
        time out, around a key that may be stale by the time it is used.
        Ryan watched the cost on 2026-10-26 -- nine calls in one turn, the
        cap spent, and the reply ending on "One more" (results 290 section
        1.5). This is the parity brief 215 named and 221 lost.

        **AND THE KEY NEVER LEAVES THE CALL, SO THE STALE CASE IS NOT
        REACHABLE FROM HERE.** The generation `search` issues is the current
        one for the whole walk, because nothing else can search this zone in
        between: the one failure 221's refusal exists to catch is a failure
        of the two-call shape.

        **ONE CALL IS NOT ONE ROUND TRIP, AND 287 IS NOT RELAXED FOR IT.**
        Every read inside -- the search's browses and loads, each descent's
        browse, each level's load -- is read twice before it is given up on.
        The ACTION is issued exactly once by `fire_action` and is never
        routed through the re-reader, which is the carve-out 287 pinned by a
        source assertion: fewer tool calls, not fewer guarantees.

        **BRIEF 658 (decision 258): AN ARTIST PLAYS AN ALBUM.** "when playing
        music the robot still always defaults to shuffling an artist. I want
        it to play an album by default, not shuffle unless directly asked."
        Asked for an artist with the default action and no `shuffle`, the
        walk goes from the artist's page to one of its albums
        (`_play_artist_album`) and fires that album's `Play Now`. `shuffle`
        fires `Shuffle` by title (his words said shuffle or mix); an action
        he named (`Start Radio` for radio or "something like") is matched
        exactly. The default is `Play Now` and nothing else: `Shuffle` is
        never the fallback for a missing `Play Now` on this path.

        Returns the chosen item, the action title fired, `action_state`
        (`confirmed` or `unconfirmed`) and `say` -- the words for the action
        that fired, so a shuffle is never reported as "playing" (293's
        correction of 04:28Z) and an album says which album it is. It does
        not return a bare `True`:
        that was `play_key`'s answer and it was the same word for "the core
        took it" and "we never heard back".
        """
        marks = BrowseMarks() if marks is None else marks
        self._check_latch(zone)
        found = self.search(zone, query, kind, 1, marks=marks)
        if not found:
            #: `search` raises for every failure it can name, so an empty
            #: list here is the core answering with a heading and no rows
            #: under it -- an answered page, which is `no_results` and not a
            #: fault, and never a silent "ok, played nothing".
            raise NoResultsError(
                f"the core's {kind} results held nothing playable")
        first = found[0]
        hierarchy, _, item_key = self._split_key(first["key"])
        api = self.connect()
        zid = self._require_zone(api, zone)
        opts = {"hierarchy": hierarchy, "zone_or_output_id": zid,
                "multi_session_key": str(zid), "item_key": item_key}
        asked_for_a_verb = (str(action).strip().lower()
                            != ACTION_PLAY_NOW.lower())
        if kind == "artist" and not shuffle and not asked_for_a_verb:
            return self._play_artist_album(zone, api, opts, zid, hierarchy,
                                           first, history, marks, query=query)
        #: 658: an ALBUM's page is `Play Album` among its tracks, every one
        #: an `action_list` (rows 1207 and 1315, Ryan's own core), so the
        #: single-action-list rule refused it (row 1315's `action_missing`);
        #: its entry is taken by title.
        if kind == "album":
            actions = self._album_actions(api, opts, zid, hierarchy,
                                          first["title"], marks)
        else:
            actions = self.walk_to_actions(api, opts, zid, hierarchy,
                                           first["title"], marks)
        #: **BY TITLE, AND A MISSING TITLE IS NEVER THE FIRST ONE INSTEAD.**
        #: `Play Now` sat at index 0 in all three of gx10-1's runs, so falling
        #: back to position would work today and would play `Add Next` the
        #: first day a core orders them differently. `_choose_action` is the
        #: one chooser both play paths use (293's amendment).
        #:
        #: **AND THE DEFAULT IS `Play Now`, NOT A PREFERENCE THAT ENDS IN A
        #: SHUFFLE** (brief 658, decision 258: "not shuffle unless directly
        #: asked"). 293's correction read row 1187's artist page -- `Shuffle`
        #: and `Start Radio`, no `Play Now` -- as "artist play IS Shuffle";
        #: an artist now plays an album above, so the one-call default names
        #: one title. `shuffle` names `Shuffle`; a title he ASKED for
        #: (`Queue`, `Add Next`, `Start Radio`) is matched exactly, and a
        #: miss is a refusal, because substituting the next plausible title
        #: for a verb is the guess this whole leg exists to remove.
        if shuffle:
            chosen = self._choose_action(actions, ACTION_SHUFFLE)
            wanted = repr(ACTION_SHUFFLE)
        elif asked_for_a_verb:
            chosen = self._choose_action(actions, action)
            wanted = repr(str(action))
        else:
            chosen = self._choose_action(actions, ACTION_PLAY_NOW)
            wanted = repr(ACTION_PLAY_NOW)
        if chosen is None:
            #: The page is already on the row: `walk_to_actions` records the
            #: level it stopped on whether it plays or not, so the refusal
            #: adds the sentence and not the evidence.
            raise ActionMissingError(
                f"the core offered no {wanted} for "
                f"{first['title']!r}: {self._shape(actions)}")
        fired = str(chosen.get("title") or action)
        state = self._fire(zone, api, opts, chosen,
                           f"{fired} {first['title']}")
        #: The same fact this method already returns, on the ROW as well, so
        #: a census over `action_fired` reads both play paths and does not
        #: have to know which tool wrote the row.
        marks.action_fired = fired
        if state == ACTION_UNCONFIRMED:
            raise PlayUnconfirmedError(
                f"{fired!r} was sent for {first['title']!r} in {zone!r} and "
                f"{UNCONFIRMED_LINE}")
        return {"title": first["title"], "subtitle": first["subtitle"],
                "action": fired, "action_state": state,
                SAY_KEY: say_action(fired, first["title"])}

    @staticmethod
    def _is_main_album(item: Mapping[str, Any]) -> bool:
        """Not a single, an EP, a compilation or a live record, as far as the
        page's own title and subtitle say. 658."""
        text = f"{item.get('title') or ''} | {item.get('subtitle') or ''}"
        return NOT_A_MAIN_ALBUM.search(text) is None

    @classmethod
    def _pick_album(cls, albums: Sequence[Mapping[str, Any]], artist: str,
                    history: Sequence[Mapping[str, Any]],
                    ) -> tuple[Mapping[str, Any], str]:
        """WHICH ALBUM, AND WHY. 658.

        One of the artist's he has played before -- `history` is
        `mind.music.albums_played`, most played first, tie to most recent,
        and an album counts here when its title is on THIS artist's page
        and its artist (when the row named one) is this artist -- else the
        first main album in the order Roon lists them, else the first album.
        """
        on_page: dict[str, Mapping[str, Any]] = {}
        for album in albums:
            on_page.setdefault(
                " ".join(str(album.get("title") or "").split()).casefold(), album)
        who = " ".join(str(artist).split()).casefold()
        for row in history:
            title = " ".join(str(row.get("album") or "").split()).casefold()
            by = " ".join(str(row.get("artist") or "").split()).casefold()
            if by and who and who not in by and by not in who:
                continue
            if title and title in on_page:
                return on_page[title], CHOSEN_PLAYED
        main = [a for a in albums if cls._is_main_album(a)]
        if main:
            return main[0], CHOSEN_MAIN
        return albums[0], CHOSEN_FIRST

    def _album_actions(self, api: Any, opts: Mapping[str, Any], zid: Any,
                       hierarchy: str, title: str,
                       marks: BrowseMarks) -> list[dict[str, Any]]:
        """From an album on the artist's page to its `Play Album` actions. 658.

        The album's page lists `Play Album` (hint `action_list`) and its
        tracks, which may be action lists too -- so the entry is taken BY
        TITLE, and only failing that by `walk_to_actions`' rule (the one
        action list on the level, or the measured one-item repeat). Every
        call is a read, read twice; no action is browsed here.
        """
        seen = str(title)
        for _ in range(PLAY_DESCENT_MAX):
            answer = read_twice(api.browse_browse, opts, marks)
            if answer is None:
                raise BrowseTimeoutError(
                    f"the core did not answer the browse into {seen!r} in "
                    f"{BROWSE_ATTEMPTS} readings ({BROWSE_CEILING_S:g} s)")
            items = self._load_checked(
                api, zid, hierarchy=hierarchy, item_key=opts.get("item_key"),
                session=str(zid), marks=marks, what=seen)
            actions = [i for i in items if str(i.get("hint") or "") == "action"]
            if actions:
                marks.note_offered(actions)
                marks.offered_count = _level_count(answer)
                return actions
            entries = [i for i in items
                       if str(i.get("hint") or "") == "action_list"]
            only = next((i for i in entries
                         if str(i.get("title") or "").strip().casefold()
                         == ALBUM_ENTRY_TITLE.casefold()), None)
            if only is None and len(entries) == 1:
                only = entries[0]
            if only is None and len(items) == 1 and (
                    str(items[0].get("title") or "").strip().casefold()
                    == seen.strip().casefold()):
                only = items[0]
            if only is None:
                marks.note_offered(items)
                marks.offered_count = _level_count(answer)
                raise ActionMissingError(
                    f"the album {title!r} offered no {ALBUM_ENTRY_TITLE!r}: "
                    f"{self._shape(items)}")
            opts = {**opts, "item_key": only.get("item_key")}
            seen = str(only.get("title") or seen)
        raise ActionMissingError(
            f"the album {title!r} kept handing back {seen!r} for "
            f"{PLAY_DESCENT_MAX} descents without offering an action")

    def _play_artist_album(self, zone: str, api: Any, opts: Mapping[str, Any],
                           zid: Any, hierarchy: str, first: Mapping[str, str],
                           history: Sequence[Mapping[str, Any]],
                           marks: BrowseMarks, query: str = "") -> dict[str, Any]:
        """**BRIEF 658: THE ARTIST'S PAGE, ONE OF ITS ALBUMS, THAT ALBUM'S
        `Play Now`.** Decision 258; brief 856 for where the albums are.

        Reads the artist's page (descending the measured one-item repeat),
        EVERY page of it against the core's own count, and takes its albums
        (hint `list` with the artist beside them, in the core's order). A
        page of headings instead of albums ("Main Albums", "Appearances",
        told apart by the empty subtitle a heading carries) is entered one
        level, the headings he did not ask for last (`_albums_under`). An
        artist page with no album -- the streaming service's artist, which
        in the search hierarchy is only `Shuffle`/`Start Radio` (rows 12058,
        14706) -- is followed by the search's own `Albums` category for the
        artist, the library's rows before the service's
        (`_play_searched_album`). It picks one (`_pick_album`), enters it to
        its `Play Album` actions and fires `Play Now` by title, once.
        **Nothing here ever shuffles**: no album anywhere is `NoAlbumError`,
        raised before any action is fired.
        """
        artist = str(first.get("title") or "")
        seen = artist
        items: list[dict[str, Any]] = []
        answer: Any = None
        for _ in range(PLAY_DESCENT_MAX):
            answer = read_twice(api.browse_browse, opts, marks)
            if answer is None:
                raise BrowseTimeoutError(
                    f"the core did not answer the browse into {seen!r} in "
                    f"{BROWSE_ATTEMPTS} readings ({BROWSE_CEILING_S:g} s)")
            items = self._load_level(api, zid, hierarchy, opts, answer, marks,
                                     seen)
            repeat = (len(items) == 1
                      and str(items[0].get("hint") or "") != "action"
                      and str(items[0].get("title") or "").strip().casefold()
                      == seen.strip().casefold())
            if not repeat:
                break
            opts = {**opts, "item_key": items[0].get("item_key")}
        else:
            raise ActionMissingError(
                f"the core kept handing back {seen!r} for {PLAY_DESCENT_MAX} "
                f"descents without showing the artist's page")
        marks.note_offered(items)
        marks.offered_count = _level_count(answer)
        albums = self._albums_under(api, zid, hierarchy, opts, items, marks,
                                    artist)
        if not albums:
            return self._play_searched_album(zone, api, zid, artist,
                                             query or artist, history, marks)
        album, chosen_by = self._pick_album(albums, artist, history)
        return self._play_album_now(zone, api, {**opts, "item_key":
                                                album.get("item_key")},
                                    zid, hierarchy, album, artist, chosen_by,
                                    FOUND_ARTIST_PAGE, marks)

    def _load_level(self, api: Any, zid: Any, hierarchy: str,
                    opts: Mapping[str, Any], answer: Any, marks: BrowseMarks,
                    what: str) -> list[dict[str, Any]]:
        """Every page of the level the session stands on. 856.

        The bound is the CORE's count from the browse's own answer, as
        `_find_on_level` pages; a short page ends it whatever the count said,
        and a level whose count was withheld is read once. Before 856 the
        artist's page was one `BROWSE_PAGE` from offset 0, so an album past
        the first hundred rows was never seen.
        """
        total = _level_count(answer)
        pages = 1 if total is None else max(
            1, (max(0, int(total)) + BROWSE_PAGE - 1) // BROWSE_PAGE)
        out: list[dict[str, Any]] = []
        offset = 0
        for _ in range(pages):
            page, answered = self._load_page(
                api, {**self._load_opts(zid, hierarchy=hierarchy,
                                        item_key=opts.get("item_key"),
                                        session=str(zid)),
                      "offset": offset}, marks)
            if not answered:
                raise BrowseTimeoutError(
                    f"the core did not answer the listing for {what} in "
                    f"{BROWSE_ATTEMPTS} readings ({BROWSE_CEILING_S:g} s); "
                    f"roonapi returns None after its poll expires")
            out.extend(page)
            if len(page) < BROWSE_PAGE:
                break
            offset += BROWSE_PAGE
        return out

    @staticmethod
    def _is_heading(item: Mapping[str, Any]) -> bool:
        """A `list` with nothing beside it: a heading, not an album. 856.

        Every album row the record holds carries its artist as the subtitle
        (rows 1189, 6072, 1367); a heading ("Albums", "Main Albums",
        "Appearances", whatever the core's language calls it) carries none.
        Structural, so no title has to be English.
        """
        return (str(item.get("hint") or "") == "list"
                and not str(item.get("subtitle") or "").strip())

    def _albums_under(self, api: Any, zid: Any, hierarchy: str,
                      opts: Mapping[str, Any], items: Sequence[Mapping[str, Any]],
                      marks: BrowseMarks, artist: str) -> list[dict[str, Any]]:
        """The artist's albums on its page, or one heading level below. 856.

        Albums on the page are its `list` rows with a subtitle. A page with
        none but headings enters them in the core's order with the ones
        `HEADING_PASSED_OVER` names moved last, takes the first heading's
        `list` rows that hold any, and steps back (`pop_levels`) from one
        that held none. Every call is a read; no action is browsed here.
        """
        lists = [dict(i) for i in items if str(i.get("hint") or "") == "list"]
        albums = [i for i in lists if not self._is_heading(i)]
        if albums:
            return albums
        headings = [i for i in lists if self._is_heading(i)]
        headings.sort(key=lambda h: HEADING_PASSED_OVER.search(
            str(h.get("title") or "")) is not None)
        for heading in headings:
            title = str(heading.get("title") or "")
            here = {**opts, "item_key": heading.get("item_key")}
            answer = read_twice(api.browse_browse, here, marks)
            if answer is None:
                raise BrowseTimeoutError(
                    f"the core did not answer the browse into {title!r} under "
                    f"{artist!r} in {BROWSE_ATTEMPTS} readings "
                    f"({BROWSE_CEILING_S:g} s)")
            level = self._load_level(api, zid, hierarchy, here, answer, marks,
                                     f"{artist!r}'s {title!r}")
            found = [dict(i) for i in level
                     if str(i.get("hint") or "") == "list"]
            if found:
                return found
            base = {k: v for k, v in opts.items() if k != "item_key"}
            if read_twice(api.browse_browse, {**base, "pop_levels": 1},
                          marks) is None:
                raise BrowseTimeoutError(
                    f"the core did not answer the step back from {title!r} "
                    f"in {BROWSE_ATTEMPTS} readings ({BROWSE_CEILING_S:g} s)")
        return []

    @staticmethod
    def _names_artist(subtitle: str, artist: str) -> bool:
        """Does a search row's subtitle name this artist? 856.

        The service's rows carry Roon's link markup (`[[id|Name]]`) and a row
        may name several artists; the match is the whole subtitle or one of
        its names, casefolded, never a substring ("The Distillers" is not
        "The Green River Distillers").
        """
        plain = " ".join(ROON_LINK.sub(r"\1", str(subtitle)).split()).casefold()
        who = " ".join(str(artist).split()).casefold()
        if not who or not plain:
            return False
        return plain == who or who in {p.strip() for p in ARTIST_SPLIT.split(plain)}

    def _play_searched_album(self, zone: str, api: Any, zid: Any, artist: str,
                             query: str, history: Sequence[Mapping[str, Any]],
                             marks: BrowseMarks) -> dict[str, Any]:
        """The artist's page held no album: the search's `Albums`. 856.

        Rows whose subtitle names the artist (or the words he used), the
        library's -- a plain subtitle -- before the service's (Roon's link
        markup), each in the core's order; `_pick_album` chooses among the
        library's when there are any, else the service's. None is
        `NoAlbumError`: nothing was fired, and the robot asks him.
        """
        names = [n for n in dict.fromkeys((artist, query)) if n]
        try:
            rows = self.search(zone, query or artist, "album",
                               ALBUM_SEARCH_LIMIT, marks=marks)
        except NoResultsError:
            rows = []
        mine = [r for r in rows
                if any(self._names_artist(r.get("subtitle") or "", n)
                       for n in names)]
        library = [r for r in mine if not ROON_LINK.search(r.get("subtitle") or "")]
        service = [r for r in mine if ROON_LINK.search(r.get("subtitle") or "")]
        pool, found_in = (library, FOUND_LIBRARY) if library else (
            service, FOUND_SERVICE)
        if not pool:
            raise NoAlbumError(
                f"{artist or query!r} has no album in his library or on the "
                f"streaming service that Roon lists; nothing was played")
        album, chosen_by = self._pick_album(pool, artist, history)
        hierarchy, _, item_key = self._split_key(album["key"])
        album_opts = {"hierarchy": hierarchy, "zone_or_output_id": zid,
                      "multi_session_key": str(zid), "item_key": item_key}
        return self._play_album_now(zone, api, album_opts, zid, hierarchy,
                                    album, artist, chosen_by, found_in, marks)

    def _play_album_now(self, zone: str, api: Any, album_opts: Mapping[str, Any],
                        zid: Any, hierarchy: str, album: Mapping[str, Any],
                        artist: str, chosen_by: str, found_in: str,
                        marks: BrowseMarks) -> dict[str, Any]:
        """Enter the album to its `Play Album` actions and fire `Play Now`,
        by title, once: track one of that album. 658, 856."""
        name = str(album.get("title") or "")
        actions = self._album_actions(api, album_opts, zid, hierarchy, name,
                                      marks)
        chosen = self._choose_action(actions, ACTION_PLAY_NOW)
        if chosen is None:
            raise ActionMissingError(
                f"the core offered no {ACTION_PLAY_NOW!r} for the album "
                f"{name!r}: {self._shape(actions)}")
        state = self._fire(zone, api, album_opts, chosen,
                           f"{ACTION_PLAY_NOW} {name}")
        marks.action_fired = ACTION_PLAY_NOW
        if state == ACTION_UNCONFIRMED:
            raise PlayUnconfirmedError(
                f"{ACTION_PLAY_NOW!r} was sent for the album {name!r} in "
                f"{zone!r} and {UNCONFIRMED_LINE}")
        return {"title": name, "subtitle": artist,
                "action": ACTION_PLAY_NOW, "action_state": state,
                ALBUM_KEY: name, ARTIST_KEY: artist, CHOSEN_BY_KEY: chosen_by,
                FOUND_IN_KEY: found_in,
                SAY_KEY: f"{say_action(ACTION_PLAY_NOW, name)} by {artist}"}

    def play_key(self, zone: str, key: str,
                 *, marks: BrowseMarks | None = None) -> bool:
        """Play one item a search returned, by the key it handed back.

        **THE KEY CARRIES ITS HIERARCHY AND THE WALK STAYS IN IT.** `play_id`
        looks like the method for this and is not: its own source hardcodes
        `"hierarchy": "browse"`, while a search browses under `"search"`, and
        an `item_key` is scoped to the hierarchy and session that issued it.
        A search key handed to `play_id` is a cross-hierarchy key that MAY
        resolve, and when it does not it fails exactly like a stale key --
        the worst failure to read afterwards. So the action walk is done here
        in the hierarchy the key came from; it is the same walk `play_id` and
        the tail of `play_media` do, pointed at the right place.

        **290 STEP 3: ITS TWO BLIND SPOTS ARE CLOSED AND ITS BARE BROWSES
        STAY BARE.** `api.browse_browse(opts)`'s answer was discarded and
        `_load` dropped `_load_page`'s `answered`, so a core that said
        nothing arrived as `library`, "the core loaded nothing" -- our slug
        for a Roon-layer fault, read by Ryan as an empty library (results 290
        section 1.3). Both answers are read now and a silence is the
        `timeout` it always was. **They are read, NOT re-read**: every browse
        in this method is on the way to an action, 287's carve-out is scoped
        to the method rather than to the last line, and a source assertion
        keeps the re-reader out of it. The recovery for a key walk is the
        model searching again; for a one-call play it is `play_music`, whose
        reads DO re-read because there is no tool call left to re-issue.

        **AND IT NO LONGER RETURNS A BARE `True` FOR AN UNANSWERED ACTION**:
        `fire_action` reads the action's answer and an unconfirmed one
        raises, so "the core took it" and "we stopped listening" are two
        answers (293).

        **293'S AMENDMENT: THE ACTION IS CHOSEN BY TITLE, AND THE LEVEL IS
        RECORDED.** This method ended on `items[0]` -- whatever action the
        core happened to list first -- and `Play Now` sat at index 0 in all
        three of gx10-1's runs, so the position was right on every page
        anyone has read and is pinned by nothing. It takes
        `PLAY_ACTION_PREFERENCE` by TITLE now, through the same
        `_choose_action` `play_music` uses, and `Start Radio`, `Queue` and
        `Add Next` are never chosen unasked.

        **AND IT IS NOT A BUG REPORT ABOUT A PLAY THAT HAPPENED.** The
        planning session's 04:09Z amendment read Ryan's 2026-10-29 turn as
        "play-by-key fired Shuffle for an album"; its correction of 04:28Z
        withdrew that. Row 1187 was an ARTIST query whose page genuinely
        offers `Shuffle` and `Start Radio` and no `Play Now`, and row 1190
        played the album `Harvest` through this walk. Nothing was fired
        wrongly. What was missing is the RECORD: this method answers `True`,
        so which action played and what the level offered were nowhere, and
        the album's action titles are unrecorded today for that reason
        alone. Both now ride the marks row (`action_fired`, `offered`).

        **THREE STATES, NOT TWO.** An unreadable level is a `timeout` and
        never an `action_missing`: a level that could not be read is not a
        level without `Play Now`, and the row tells them apart by
        `offered` being `null` under `browse_state: abandoned` against a
        page that is there.
        """
        marks = BrowseMarks() if marks is None else marks
        api = self.connect()
        zid = self._require_zone(api, zone)
        self._check_latch(zone)
        hierarchy, gen, item_key = self._split_key(key)
        #: **THE STALE-KEY REFUSAL, BEFORE ANY BROWSE.** A later search in this
        #: zone reset the session with `pop_all`, so this `item_key` no longer
        #: addresses what the model was shown -- it may address something else
        #: entirely. Refusing is the only safe answer: the failure mode of
        #: browsing it is music starting that nobody asked for.
        current = self._search_gen.get(str(zid), 0)
        if gen != current:
            raise StaleKeyError(
                f"{key!r} is from an earlier search in {zone!r} "
                f"(search {gen}, current {current}); search again and play a "
                f"key from that answer")
        opts = {"hierarchy": hierarchy, "zone_or_output_id": zid,
                "multi_session_key": str(zid), "item_key": item_key}
        level = self._browse_checked(api, opts, key, marks)
        items = self._load_checked(api, zid, hierarchy=hierarchy,
                                   item_key=item_key, session=str(zid),
                                   what=repr(key), marks=marks)
        first = items[0] if items else None
        if first is None:
            raise NoResultsError(
                f"the core answered for {key!r} and the level was empty")
        hint = str(first.get("hint") or "")
        #: An `action_list` is one level above the actions ("Play Now", "Queue",
        #: "Start Radio"); an `action` is already one. Anything else is a LIST,
        #: and browsing it would silently navigate instead of playing.
        if hint == "action_list":
            level = self._browse_checked(
                api, {**opts, "item_key": first.get("item_key")}, key, marks)
            items = self._load_checked(api, zid, hierarchy=hierarchy,
                                       item_key=first.get("item_key"),
                                       session=str(zid), what=repr(key),
                                       marks=marks)
            first = items[0] if items else None
            hint = str((first or {}).get("hint") or "")
        actions = [i for i in items if str(i.get("hint") or "") == "action"]
        if not actions:
            raise LookupError(
                f"{key!r} is not playable here: the core offered "
                f"{str((first or {}).get('title') or '(nothing)')!r} with hint {hint!r}")
        #: **THE LEVEL IS ON THE ROW WHETHER IT PLAYS OR NOT.** Recorded
        #: before the choice, not inside the refusal: "what the core offered"
        #: is the measurement 293's correction asks for, and a page that only
        #: appears when the walk fails cannot answer what an album's action
        #: level holds on the day one plays.
        marks.note_offered(actions)
        marks.offered_count = _level_count(level)
        chosen = self._choose_action_preferred(actions)
        if chosen is None:
            raise ActionMissingError(
                f"the core offered nothing that plays {key!r}: it offered "
                f"{self._shape(actions)}, and none of "
                f"{', '.join(repr(t) for t in PLAY_ACTION_PREFERENCE)} is "
                f"among them")
        title = str(chosen.get("title") or "")
        state = self._fire(zone, api, opts, chosen,
                           f"{title} for the item behind {key}")
        marks.action_fired = title
        if state == ACTION_UNCONFIRMED:
            raise PlayUnconfirmedError(
                f"{title!r} for {key!r} was sent to {zone!r} and "
                f"{UNCONFIRMED_LINE}")
        return True

    @staticmethod
    def _browse_checked(api: Any, opts: Mapping[str, Any], what: Any,
                        marks: BrowseMarks | None = None,
                        ) -> Mapping[str, Any]:
        """One browse, its answer READ, and deliberately not re-read. 290.

        Bare on purpose: see `play_key`'s docstring and 287's source
        assertion. Reading the answer is not retrying it -- the fault 290
        section 1.3 names is that it was never even looked at.

        **IT COUNTS ITSELF NOW** (293 part 3). `marks` records the attempt
        and its duration without re-reading anything, because a `browse_calls`
        that leaves out every browse on the key walk is an instrument that
        under-reports its own subject -- the same shape as the `answered`
        flag this method exists to stop dropping.
        """
        started = time.monotonic()
        answered = api.browse_browse(dict(opts))
        if marks is not None:
            marks.attempts += 1
            marks.ms.append(int(round((time.monotonic() - started) * 1000)))
        if not isinstance(answered, Mapping):
            raise BrowseTimeoutError(
                f"the core did not answer the browse for {what!r}; "
                f"roonapi returns None after its poll expires")
        #: **AND IT HANDS BACK THE ANSWER IT READ.** The core states the
        #: level's own `list.count` here and `play_key` threw it away, so a
        #: page cut at `BROWSE_PAGE` could not say it was cut. Returning it
        #: is not a second request.
        return answered

    def play_path(self, zone: str, path: Sequence[str]) -> bool:
        """`play_media` kept for what it is for: a GENUINE path from the root.

        Behind its own argument, never reached by a search, because the whole
        pre-221 defect was a `[kind, query]` pair posing as a path.

        **256 STEP 3c: A TIMED-OUT CORE ARRIVES HERE AS A `TypeError` FROM
        INSIDE THE LIBRARY.** `roonapi/roonapi.py:597` does
        `self.browse_browse(opts)["list"]["count"]` and `browse_browse`
        returns `None` when its `_request` poll expires, so the subscript
        raises `TypeError: 'NoneType' object is not subscriptable`. All six
        `roon_play` calls in the record carry it -- both post-221 and all
        four before.

        Reported as `library` it reads like our bug; it is the core not
        answering, which is `timeout` and the same condition 3b names on the
        search path. **The catch is as narrow as it can be made**: only
        `TypeError`, only around this one library call, and the original is
        chained so a genuine type error in our own arguments is still
        readable in the traceback rather than relabelled out of existence.
        """
        api = self.connect()
        zid = self._require_zone(api, zone)
        try:
            return bool(api.play_media(zid, list(path)))
        except TypeError as exc:
            raise BrowseTimeoutError(
                "the core did not answer the browse this play needed; "
                "roonapi subscripts its own timed-out request") from exc

    def transport(self, zone: str, action: str) -> bool:
        api = self.connect()
        return bool(api.playback_control(self._zone_id(api, zone), action))

    def volume(self, zone: str, percent: int) -> bool:
        """Set the zone's level to `percent`. **ABSOLUTE, and it was RELATIVE.**

        **318 FOUND THIS BY NEEDING IT.** `roon_volume`'s own schema says "Set
        a zone's volume, 0 to {cap} percent", the comment above
        `VOLUME_CAP_KEY` says "`roon_volume` takes an ABSOLUTE", and this line
        called `change_volume_percent`, whose vendored docstring reads "Change
        the volume of an output by a RELATIVE amount"
        (`roonapi/roonapi.py:286-297`, roonapi 0.1.6) and whose last argument
        to `change_volume_raw` is the string `"relative"`. So a tool that
        promised "set it to 8" would have raised the room by 8 instead -- the
        label-not-the-arithmetic fault, on the one call Ryan's own music rule
        rests on ("volume 8", RYAN-DECISIONS 26 answer 4).

        **NOTHING LIVE CHANGES BY FIXING IT.** `roon_volume` has never been
        called on this store: measured read-only on gx10-1 2026-10-30 over
        `ledger` `source='gateway'`, `$.event='tool_call'`, grouped by
        `$.tool` -- `roon_search` 31, `roon_play` 10, `roon_browse` 8,
        `roon_zones` 5, `roon_play_music` 3, `roon_now_playing` 2,
        `roon_transport` 1, and `roon_volume` ABSENT from the grouping. So
        this corrects an arithmetic before its first use rather than changing a
        behaviour anybody has seen.

        `set_volume_percent` returns None for a fixed-volume endpoint, which
        is False here: a zone with no volume control refuses rather than
        reporting a level it cannot set.
        """
        api = self.connect()
        output = self._output_id(api, zone)
        return bool(api.set_volume_percent(output, percent)) if output else False

    def zone_volume(self, zone: str) -> int | None:
        """The zone's level now, 0 to 100, or None. 318's restore needs it.

        His rule sets the volume BEFORE the first note and puts it back when
        the music stops, and until now nothing in this module could read a
        level: the zone rows carry `state`, `title` and `artist` and no
        volume, so a restore had nothing to aim at. The library has had the
        reader all along (`get_volume_percent`, roonapi 0.1.6), scaled to the
        same 0-100 `volume` writes against.

        **None IS ABSENT AND NEVER A ZERO**: no output for the zone, or an
        endpoint with fixed volume (the library's own `None`). A caller that
        read 0 for either would turn his speakers off trying to be polite.
        """
        api = self.connect()
        output = self._output_id(api, zone)
        if not output:
            return None
        level = api.get_volume_percent(output)
        return None if level is None else int(level)

    @staticmethod
    def _zone_id(api: Any, zone: str) -> Any:
        for zid, row in (api.zones or {}).items():
            if str(row.get("display_name") or "") == zone:
                return zid
        return None

    #: `_first_zone_id` IS GONE (221). It was `next(iter(api.zones or {}), None)`,
    #: a positional pick out of a listing of everything, and its only caller was
    #: the search that could never run.

    @classmethod
    def _require_zone(cls, api: Any, zone: str) -> Any:
        zid = cls._zone_id(api, zone)
        if zid is None:
            raise LookupError(f"no zone named {zone!r}")
        return zid

    #: `_load` IS GONE (290 step 3). It was `_load_page(...)[0]` -- the
    #: unchecked load -- and every one of its four call sites wanted the
    #: checked one. Removed rather than left beside `_load_checked`, because
    #: a second speller of a load that silently eats the `answered` flag is
    #: how the fault 256 split on the search path survived at three more
    #: sites for a month.

    @classmethod
    def _load_checked(cls, api: Any, zid: Any, *, what: str,
                      **kwargs: Any) -> list[dict[str, Any]]:
        """`_load`, with the flag it throws away RAISED instead. 290 step 3.

        **THIS IS THE THIRD SITE OF ONE FAULT FAMILY AND IT WAS NEVER
        COVERED** (results 290 section 1.3). `_load_page` returns
        `(items, answered)` and exists precisely to keep "the core said
        nothing" apart from "the core said nothing was there" -- 256 step 3b
        built it for that, 256 step 3c caught the same shape in `play_path`
        -- and `_load` ends `return cls._load_page(...)[0]`, dropping
        `answered` on the floor. Every `play_key` load went through `_load`,
        so a dead socket reached Ryan as `reason: library`, "the core loaded
        nothing", which is our word for "something in the Roon layer went
        wrong" and reads as his library being empty. It is a `timeout`.

        An ANSWERED empty page still returns `[]`: that is a real and
        different reading and the caller's own refusal names it.
        """
        opts_items, answered = cls._load_page(
            api, cls._load_opts(zid, **kwargs), kwargs.get("marks"))
        if not answered:
            raise BrowseTimeoutError(
                f"the core did not answer the listing for {what} in "
                f"{BROWSE_ATTEMPTS} readings ({BROWSE_CEILING_S:g} s); "
                f"roonapi returns None after its poll expires")
        return opts_items

    @staticmethod
    def _load_opts(zid: Any, *, hierarchy: str = SEARCH_HIERARCHY,
                   count: int = BROWSE_PAGE, item_key: Any = None,
                   session: Any = None,
                   marks: BrowseMarks | None = None) -> dict[str, Any]:
        """The load request `_load` builds, as DATA so the checked and
        unchecked loads cannot drift into two different requests."""
        del marks
        opts: dict[str, Any] = {
            "hierarchy": hierarchy, "zone_or_output_id": zid,
            "multi_session_key": str(session if session is not None else zid),
            "offset": 0, "count": int(count)}
        if item_key is not None:
            opts["item_key"] = item_key
        return opts

    @staticmethod
    def _load_page(api: Any, opts: Mapping[str, Any],
                   marks: BrowseMarks | None = None,
                   ) -> tuple[list[dict[str, Any]], bool]:
        """The items, AND whether the core answered at all. 256 step 3b.

        **`_load` COLLAPSED THOSE TWO AND THAT IS WHY A TIMEOUT WAS
        UNREADABLE.** It was
        `list(((api.browse_load(opts) or {}).get("items")) or [])`, so a
        `None` from a timed-out `roonapi` `_request` and a genuine empty page
        both became `[]`. Every caller downstream then had one value standing
        for "the core said nothing" and "the core said nothing was there",
        which is this repository's recurring fault in its smallest form: an
        absence read as a value.

        `answered` is whether `browse_load` returned a MAPPING. It does not
        ask whether the mapping had items -- an answered empty page is a real
        and different reading, and conflating it back in here would undo the
        split one line below where it was made.

        **287: AND IT IS NOW READ TWICE BEFORE `answered` IS FALSE.** A load
        is a pure read of the level the session already stands on, so a
        re-read cannot move the walk or start anything; `marks` defaults to a
        throwaway so a caller that does not want the record still gets the
        retry (`play_key`'s loads among them).
        """
        page = read_twice(api.browse_load, opts,
                          BrowseMarks() if marks is None else marks)
        if page is None:
            return [], False
        return list(page.get("items") or []), True

    @staticmethod
    def _titles(items: Sequence[Mapping[str, Any]]) -> list[str]:
        return [str(i.get("title") or "") for i in items if i.get("title")]

    @staticmethod
    def _category(items: Sequence[Mapping[str, Any]], want: str) -> Any:
        """The heading's `item_key`, matched case-insensitively, or None.

        Case-insensitive and nothing cleverer: a fuzzy match here would turn
        "the core calls it something else" into a wrong category, which is the
        failure the caller's LookupError exists to make visible.
        """
        for item in items:
            if str(item.get("title") or "").strip().lower() == want.lower():
                return item.get("item_key")
        return None

    @staticmethod
    def _split_key(key: str) -> tuple[str, int, str]:
        hierarchy, _, rest = str(key).partition(":")
        gen, _, item_key = rest.partition(":")
        if (not item_key or hierarchy not in BROWSE_HIERARCHIES
                or not gen.isdigit()):
            raise ValueError(
                f"{key!r} is not a key from roon_search "
                f"(wanted <hierarchy>:<search>:<item_key>, hierarchy one of "
                f"{', '.join(sorted(BROWSE_HIERARCHIES))})")
        return hierarchy, int(gen), item_key

    @classmethod
    def _output_id(cls, api: Any, zone: str) -> Any:
        for row in (api.zones or {}).values():
            if str(row.get("display_name") or "") == zone:
                outputs = row.get("outputs") or []
                return outputs[0].get("output_id") if outputs else None
        return None


@dataclasses.dataclass
class _Live:
    """One core's live adapter, and the token it was built for."""

    adapter: Any
    token: str | None
    at: float


class RoonClients:
    """ONE Roon client per core, built once, reused, and CLOSED on rebuild.

    **WHAT THIS REPLACES, AND WHY THE CACHE COULD NOT LIVE IN THE ADAPTER.**
    `RoonAdapter.connect` has always memoised its own `RoonApi`; what leaked
    was the ADAPTER. `_family()` and `now_playing_source`'s inner `source()`
    each read `built = adapter or RoonAdapter(host, port, token)`, so each
    call made a new adapter and its first use made a new client, and nothing
    closed the one before. Results 290 section 1.2a counted the result on the
    live brain: one reconnect loop at 05:30:00Z, eight at 06:33Z, 23 cycles a
    minute, every Roon call inside it refused `Connection is not (yet)
    ready!`. The holder is therefore above the adapter and not inside it.

    **THE TOKEN IS STILL READ ON EVERY CALL, AND A CHANGE STILL REBUILDS.**
    That is the late-binding both call sites were written for: the token file
    appears when Ryan clicks Enable with the brain already running. What
    changes is that the rebuild now CLOSES the client it replaces, so the
    pairing click costs one stopped socket thread instead of one leaked one.

    **AND THE STORM DETECTOR LIVES HERE**, because the repair it performs is
    this object's: close the clients and let the next caller build one. It
    never restarts anything, and after one rebuild it holds for
    `STORM_HOLD_S`; a storm inside that hold is a storm the rebuild did not
    cure, so it writes its row, says so on the status line, and stops.
    """

    def __init__(self, *, watch: Any = None, clock: Any = None,
                 factory: Any = None) -> None:
        self._watch = watch
        self._clock = clock or time.monotonic
        self._factory = factory
        #: Re-entrant: `_close` runs under it from `get` and from `sweep`.
        self._lock = threading.RLock()
        self._live: dict[tuple[str, int], _Live] = {}
        #: Counters, for the census and for the test that counts over time.
        self.built = 0
        self.released = 0
        self.stopped = 0
        self.rebuilds = 0
        self.halted = False
        self._last_rebuild_at: float | None = None

    @property
    def watch(self) -> Any:
        """Resolved at call time: a test swaps the module singleton."""
        return self._watch if self._watch is not None else SOCKET_WATCH

    def live(self) -> int:
        """How many clients this process is holding. THE COUNT THAT MATTERS.

        Flat across probe intervals is the fix; one more per interval is the
        defect. It counts adapters held, not sockets open, because an adapter
        this holder has released can no longer make one.
        """
        with self._lock:
            return len(self._live)

    # ----------------------------------------------------------- the handout

    def get(self, host: str, port: int, token: str | None) -> Any:
        key = (str(host), int(port))
        with self._lock:
            live = self._live.get(key)
            if live is not None and live.token == token:
                return live.adapter
            if live is not None:
                self._close(key, live)
            factory = self._factory or RoonAdapter
            adapter = factory(key[0], key[1], token)
            self._live[key] = _Live(adapter, token, self._clock())
            self.built += 1
            return adapter

    def drop(self, host: str, port: int) -> bool:
        """BRIEF 510: close one core's client so the next `get` builds anew."""
        key = (str(host), int(port))
        with self._lock:
            live = self._live.get(key)
            if live is None:
                return False
            return self._close(key, live)

    def close_all(self) -> int:
        """Stop every client. The shutdown path and the storm repair share it."""
        with self._lock:
            keys = list(self._live)
            return sum(1 for key in keys if self._close(key, self._live[key]))

    def _close(self, key: tuple[str, int], live: _Live) -> bool:
        self._live.pop(key, None)
        self.released += 1
        stopped = False
        try:
            stopped = bool(live.adapter.close())
        except Exception as exc:  # noqa: BLE001 - a repair never raises
            log.warning("roon: releasing the client for %s:%d failed (%s: %s)",
                        key[0], key[1], type(exc).__name__, exc)
        if stopped:
            self.stopped += 1
        return stopped

    # ---------------------------------------------------------- the detector

    def sweep(self, *, store: Any = None, status: Any = None,
              now: float | None = None) -> dict[str, Any]:
        """Read the watch; on a storm, rebuild once, then hold, then stop.

        Returns the reading with an `action` added -- `""` on every state but
        a storm, so a caller can record a sweep that did nothing without
        inventing a verdict for it. It never raises: the probe that calls it
        is worth more than the repair.
        """
        at = self._clock() if now is None else float(now)
        reading = dict(self.watch.reading(at))
        reading["action"] = ""
        if reading.get("state") != STORM_ACTIVE:
            return reading
        with self._lock:
            if self.halted:
                #: Already stopped trying. The row was written when we
                #: stopped; `ledger` is never pruned, so a second one per
                #: sweep for ever is a worse instrument than one.
                reading["action"] = STORM_ACTION_HALTED
                return reading
            held = (self._last_rebuild_at is not None
                    and at - self._last_rebuild_at < STORM_HOLD_S)
            if held:
                self.halted = True
                reading["action"] = STORM_ACTION_HALTED
            else:
                self.close_all()
                self.rebuilds += 1
                self._last_rebuild_at = at
                reading["action"] = STORM_ACTION_REBUILT
                #: The fliers are reaped; counting their last cycles against
                #: the next window would trip the detector on its own repair.
                self.watch.clear_window()
            reading["rebuilds"] = self.rebuilds
        self._record(reading, store=store, status=status)
        return reading

    def _record(self, reading: Mapping[str, Any], *, store: Any,
                status: Any) -> None:
        log.warning(
            "roon: socket storm, %s reconnects in %.0f s over %s client(s); "
            "%s", reading.get("reconnects"), float(reading.get("window_s") or 0.0),
            reading.get("clients"), reading.get("action"),
        )
        if status is not None and reading.get("action") == STORM_ACTION_HALTED:
            with contextlib.suppress(Exception):
                status.detail = STORM_HALTED_DETAIL
                status.line = STORM_HALTED_LINE
        if store is None:
            return
        payload = {
            "event": STORM_EVENT,
            "integration": NAME,
            "action": reading.get("action"),
            "reconnects": reading.get("reconnects"),
            "window_s": reading.get("window_s"),
            "threshold": reading.get("threshold"),
            "clients": reading.get("clients"),
            "disconnects": reading.get("disconnects"),
            "rebuilds": self.rebuilds,
        }
        try:
            store.append("ledger", {"source": STORM_SOURCE, "json": payload},
                         writer=STORM_WRITER)
        except Exception:  # noqa: BLE001 - the repair outranks its row
            log.warning("roon: the %s row could not be written", STORM_EVENT,
                        exc_info=True)

    def reset(self) -> None:
        """For a test that owns this singleton, and for nothing else."""
        with self._lock:
            self.close_all()
            self.built = self.released = self.stopped = self.rebuilds = 0
            self.halted = False
            self._last_rebuild_at = None


#: The one holder. `build()` and `now_playing_source` share it, so a process
#: with one core has one client whichever of them asks first.
CLIENTS = RoonClients()


def now_playing_source(env: IntegrationEnv | None, *, adapter: Any = None,
                       clients: Any = None) -> Any:
    """The scrobbler's `source`, LATE-BINDING on the paired state, or None.

    **THE TOKEN IS READ ON EVERY CALL AND NOT ONCE AT BUILD**, for the reason
    `_family` reads it on every probe: the file appears when gx10-1 runs the
    pairing script and Ryan clicks Enable, with the brain already running. A
    source bound once at startup would leave the scrobbler on the stub until
    the next restart for a click that had already happened -- and "it is not
    paired" would be indistinguishable from "it was not paired an hour ago",
    which is the state-row-outlives-its-cause fault at a seam that cannot
    report it.

    BRIEF 510: the source carries its link (`source.link()`, one of
    `LINK_STATES` with its reason) and its listeners (`source.listen(fn)`,
    `fn(reading)` on every change of the zone, from the client's socket
    thread). A tick that finds the core silent on an open socket drops the
    client, so the next tick builds a new one: the reconnect is ours, and it
    is said once each way (`MusicLink.note`).

    Returns None when `ROON_CORE` is absent, which is the one state that
    cannot change under a running brain without an env edit and a restart.
    """
    core = env.get("ROON_CORE") if env is not None else None
    if not core:
        return None
    host, port = split_core(str(core))
    path = token_path(env)
    zone_key = (env.get(MUSIC_ZONE_KEY) if env is not None else None) or ZONE_DEFAULT
    link = MusicLink(zone_key)

    async def source(zone: str) -> dict[str, Any] | None:
        token = read_token(path)
        if not token:
            #: UNPAIRED. `RoonNowPlaying` turns a None into `{"ok": false}`
            #: with its own reason, which the scrobbler records as a skip --
            #: never as a failure and never as silence. 510: and as
            #: `unauthorised`, which is what it is.
            link.note(LINK_UNAUTHORISED, NO_TOKEN_WHY)
            return None
        #: 292: THE HOLDER, NOT A NEW ADAPTER. This line read `adapter or
        #: RoonAdapter(host, port, token)` and ran every ten minutes
        #: (`SCROBBLE_CRON`, `*/10`), so the scrobbler alone built one client
        #: an interval and closed none of them.
        held = clients if clients is not None else CLIENTS
        built = adapter if adapter is not None else held.get(host, port, token)
        link.watch(built)
        try:
            reading = await adapter_now_playing(built, zone_key)(zone)
        except LinkError as exc:
            link.note(exc.state, exc.why)
            if exc.silent and adapter is None:
                #: The socket is open and the core is not answering: the
                #: client believes itself connected and is not. Close it;
                #: the next tick builds a new one.
                held.drop(host, port)
            raise
        link.note(LINK_LINKED)
        if getattr(built, "stale_reads", 0) and adapter is None:
            #: The core answered playing where the subscription did not: the
            #: zone events have stopped. A new client re-subscribes.
            log.warning("roon: the zone subscription was behind the core; "
                        "rebuilding the client")
            held.drop(host, port)
        return reading

    source.link = link.reading  # type: ignore[attr-defined]
    source.listen = link.listen  # type: ignore[attr-defined]
    return source


def adapter_now_playing(adapter: Any, zone_key: str) -> Any:
    """The scrobbler's `source`, from the adapter. Retires `stub_now_playing`.

    Shape-compatible with the stub by construction: it returns the same
    `{state, title, artist, album, zone}` or None that `RoonNowPlaying`
    already unwraps, so `briefing_music` is untouched -- which is step 1's
    census finding and the reason the seam was worth having.

    BRIEF 510: an adapter that can ASK the core (`ask_zones`,
    `ask_now_playing`) is asked; one that cannot (a double of our adapter) is
    read as before.
    """

    async def source(zone: str) -> dict[str, Any] | None:
        want = zone or zone_key
        ask_zones = getattr(adapter, "ask_zones", None)
        ask_one = getattr(adapter, "ask_now_playing", None)
        if want == ZONE_ANY:
            rows = await asyncio.to_thread(
                ask_zones if callable(ask_zones) else adapter.zones)
            playing = [z for z in rows if z.get("state") == "playing"]
            if not playing:
                return None
            if callable(ask_zones):
                return _reading(playing[0], playing[0]["zone"])
            want = playing[0]["zone"]
        if callable(ask_one):
            return await asyncio.to_thread(ask_one, want)
        return await asyncio.to_thread(adapter.now_playing, want)

    return source


class NoResultsError(LookupError):
    """The core answered and has nothing. 256 step 3b. **NOT A FAULT.**

    Its own class so the tool can give it its own slug and a census can count
    "his library does not contain it" apart from "the search is broken". The
    two were one refusal until now, and that is why he was told searching was
    not working when at least half the time it was working correctly.
    """


class BrowseTimeoutError(LookupError):
    """The core did not answer at all. 256 step 3b.

    `roonapi` 0.1.6's `_request` polls 50 x 0.05 s = 2.5 s and then returns
    `None`; a search makes two, which is the ~5,030 ms the record shows. The
    library then subscripts that `None` in places, which is step 3c.
    """


class HeadingMissingError(LookupError):
    """The core answered with headings and none was the one asked for.

    256 step 3b. **THE ONLY ONE OF THE THREE THAT IS EVIDENCE ABOUT
    `SEARCH_CATEGORY`.** Its message carries what the core DID offer, which
    is what a later reader needs to correct the four titles -- and which no
    call in the record has ever produced, because none got this far.

    **286 NARROWED IT TO THE TITLES THE CORE HAS NEVER SAID.** A search page
    lists only the categories that have hits (results 286 section 1.7), so an
    absent heading is ambiguous exactly once: when we have never read that word
    off a page of the core's. For the three in `SEARCH_CATEGORY_OBSERVED` the
    ambiguity is gone and the answer is `NoResultsError`; this class now means
    "the title we asked for is unconfirmed AND absent", which today is
    `Playlists` alone, and the discriminator that would settle it is a search
    whose results include a playlist.
    """


class ActionMissingError(LookupError):
    """The walk reached a level and the action asked for was not on it. 293.

    **ITS OWN CLASS BECAUSE IT IS THE MEASUREMENT THAT IS MISSING, NOT THE
    LIBRARY.** `library` would read as "something in the Roon layer went
    wrong" and `no_results` as "he does not own it", and both are false: the
    core answered, the item exists, and the page it offered is not one this
    repository has ever read. Results 290 section 2.10 names that page as
    ABSENT for an album and asks for one more probe descent to capture it;
    this refusal captures it instead, on the live robot, in the error string
    and so on the `tool_call` row, the first time Ryan asks for an album.
    """


class NoAlbumError(LookupError):
    """Asked for an artist, and no album of theirs anywhere Roon lists one.

    BRIEF 856: neither the artist's page (nor a heading below it) nor the
    search's `Albums` category -- his library, then the streaming service --
    named one. **NOTHING WAS FIRED**: the default is an album, a shuffle is
    his word to give (decision 258), so the robot tells him and asks.
    """


class PlayUnconfirmedError(LookupError):
    """An action was fired into this zone and the core did not answer. 293.

    **THE ONE REFUSAL THAT IS NOT A PROMISE THAT NOTHING HAPPENED.** Every
    other slug on this surface means no action was issued. This one means one
    WAS, and whether it played is unknown from here. It is raised twice: once
    by the call that fired it, and again by a later play into the same zone
    while the latch stands, because an automatic second attempt is the one
    thing that turns an ambiguous play into a double one.
    """


class StaleKeyError(LookupError):
    """A play key from a search this zone has since replaced (221 step 1).

    Its own class so the tool can give it a REASON SLUG and a census can count
    "the model played a key it had been shown two searches ago" apart from "the
    core could not find it", which want different fixes.
    """


#: **A REASON IS A SLUG, NOT A SENTENCE** (brief 221 step 3). The row records our
#: own refusal reason, and a sentence would carry whatever the sentence carries --
#: a zone name, a path, a query that is Ryan's words. A closed set of slugs is
#: countable and can hold nothing of his.
REASON_STALE_KEY = STALE_KEY_REASON
REASON_BAD_TYPE = "bad_type"
REASON_BAD_ZONE = "bad_zone"
REASON_KEY_OR_PATH = "key_or_path"
REASON_BAD_PATH = "bad_path"
REASON_BAD_PERCENT = "bad_percent"
REASON_OVER_CAP = "over_cap"
#: BRIEF 929: a volume call of the robot's own above `OWN_VOLUME_CAP`. Its own
#: slug, so the `tool_calls` row that carries it is countable apart from his.
REASON_OWN_OVER_CAP = "own_over_cap"
#: BRIEF 929: a restore of its own while the zone still plays, or above the
#: level its own record found. Each its own slug.
REASON_RESTORE_PLAYING = "restore_while_playing"
REASON_RESTORE_ABOVE = "restore_above_found"
REASON_BAD_ACTION = "bad_action"
#: BRIEF 658: `shuffle` on `roon_play_music` was not a boolean, or came with
#: another verb. Its own slug so a census can see the new argument misused.
REASON_BAD_SHUFFLE = "bad_shuffle"
REASON_CORE_REFUSED = "core_refused"
REASON_LIBRARY = "library"
#: **256 STEP 3b: THREE SLUGS OUT OF ONE.** Every search failure in the record
#: reported `library`, which is the slug for "something in the Roon layer went
#: wrong". Three different things were wearing it, they want three different
#: responses from the robot, and one of them is not a failure at all:
#:
#:   `no_results`      the core answered, promptly, that it has nothing.
#:                     NOT AN ERROR. The robot should say it found nothing,
#:                     and a census counting these as faults is counting
#:                     Ryan's library as a defect.
#:   `timeout`         the core did not answer. `roonapi` 0.1.6's `_request`
#:                     polls 50 x 0.05 s and returns None, and `search` makes
#:                     two, which is the ~5,030 ms in 3 of 6 calls.
#:   `heading_missing` the core answered with headings and none was the one
#:                     asked for. THIS is the `SEARCH_CATEGORY` question, and
#:                     it is the only one of the three that would mean the
#:                     four titles above are wrong.
REASON_NO_RESULTS = "no_results"
REASON_TIMEOUT = "timeout"
REASON_HEADING_MISSING = "heading_missing"
#: 287: `roon_browse` was pointed at something that would play. Its own slug
#: because a census must be able to see the read tool being used as a play
#: tool -- which is the shape of the fault that produced this tool (286
#: section 3.8) -- rather than reading it as a library error.
REASON_WOULD_PLAY = "would_play"
#: 293: the core answered and the level did not hold the action asked for.
#: Counted apart from `library` and `no_results` because the fix it points at
#: is a MEASUREMENT of a page nobody has read (results 290 section 2.10), not
#: a repair of the Roon layer and not a gap in his library.
REASON_ACTION_MISSING = "action_missing"
#: 293: an action was fired and the core did not answer it. The only slug on
#: this surface that does not promise nothing happened.
REASON_PLAY_UNCONFIRMED = "play_unconfirmed"
#: BRIEF 609: the core could not be reached (its socket down, a 503 while it
#: comes up). The robot says so plainly; nothing was played or changed.
REASON_UNREACHABLE = "unreachable"
#: BRIEF 856: asked for an artist, no album of theirs was found anywhere; nothing
#: was played, and the robot asks him rather than shuffling unasked.
REASON_NO_ALBUM = "no_album"
NO_ALBUM_TEXT = ("Nothing was played: Roon lists no album by that artist, in "
                 "his library or on the streaming service. Tell him so in a "
                 "few words and ask whether he wants a shuffle of the artist "
                 "or a radio from them; start neither unless he says.")
REFUSAL_REASONS = frozenset({
    REASON_STALE_KEY, REASON_BAD_TYPE, REASON_BAD_ZONE, REASON_KEY_OR_PATH,
    REASON_BAD_PATH, REASON_BAD_PERCENT, REASON_OVER_CAP, REASON_OWN_OVER_CAP,
    REASON_RESTORE_PLAYING, REASON_RESTORE_ABOVE, REASON_BAD_ACTION,
    REASON_BAD_SHUFFLE, REASON_CORE_REFUSED, REASON_LIBRARY,
    REASON_NO_RESULTS, REASON_TIMEOUT, REASON_HEADING_MISSING,
    REASON_WOULD_PLAY, REASON_ACTION_MISSING, REASON_PLAY_UNCONFIRMED,
    REASON_UNREACHABLE, REASON_NO_ALBUM,
})


#: BRIEF 929: the turn sources that are his (`engine._turn_source`).
HIS_SOURCES = frozenset({"voice", "web"})


def his_turn(ctx: Any) -> bool:
    """BRIEF 929: is this call his own turn's? The provenance the engine
    already stamps on every `ToolContext` (406's `turn_source`, 738's
    `pass_kind`, 177's `read_only`): his voice or web turn, not a pass, not
    read-only. Anything else -- the activities seam, a pass, no context at
    all -- is the robot's own initiative: the TIGHT direction."""
    if ctx is None:
        return False
    return (getattr(ctx, "turn_source", None) in HIS_SOURCES
            and not getattr(ctx, "pass_kind", None)
            and not getattr(ctx, "read_only", False))


def _unreached(why: str) -> dict[str, Any]:
    """BRIEF 609: the music system could not be reached, as a plain result
    the model words to him: why, and that nothing was done."""
    why = sanitize_error(why or NOT_CONNECTED_WHY)
    return {"ok": False, "reason": REASON_UNREACHABLE, "error": why,
            "text": ("Could not reach the music system (" + why + "). Nothing was "
                     "played, changed or read. Tell him plainly that you could not "
                     "reach the music system; never say that music is playing.")}


def _refusal(exc: BaseException) -> dict[str, Any]:
    """Every executor's error shape. `{"ok": false, "error": ...}`, never a raise."""
    if isinstance(exc, LinkError) and exc.state == LINK_UNLINKED:
        return _unreached(exc.why)  # BRIEF 609
    if isinstance(exc, NoAlbumError):  # BRIEF 856: say so and ask
        return {"ok": False, "reason": REASON_NO_ALBUM,
                "error": sanitize_error(f"{type(exc).__name__}: {exc}"),
                "text": NO_ALBUM_TEXT}
    return {"ok": False,
            #: ORDER IS BY SPECIFICITY and every one of these is a
            #: `LookupError`, so `isinstance` against the base would swallow
            #: all four. 256 step 3b.
            "reason": (REASON_STALE_KEY if isinstance(exc, StaleKeyError)
                       else REASON_WOULD_PLAY
                       if isinstance(exc, ReadOnlyBrowseError)
                       else REASON_PLAY_UNCONFIRMED
                       if isinstance(exc, PlayUnconfirmedError)
                       else REASON_ACTION_MISSING
                       if isinstance(exc, ActionMissingError)
                       else REASON_NO_RESULTS if isinstance(exc, NoResultsError)
                       else REASON_TIMEOUT if isinstance(exc, BrowseTimeoutError)
                       else REASON_HEADING_MISSING
                       if isinstance(exc, HeadingMissingError)
                       else REASON_LIBRARY),
            "error": sanitize_error(f"{type(exc).__name__}: {exc}")}


def _albums_played(store: Any) -> list[dict[str, Any]]:
    """BRIEF 658: `mind.music.albums_played`, or no history if it raises."""
    try:
        from mind import music as mind_music

        return list(mind_music.albums_played(store))
    except Exception:  # noqa: BLE001 - no history is a main album, not a refusal
        log.warning("roon: the album history could not be read", exc_info=True)
        return []


def build_transport(status: IntegrationStatus, address: str, adapter: Any,
                    *, volume_cap: int = VOLUME_CAP_DEFAULT) -> list[Tool]:
    """The eight transport tools, every schema CLOSED. (Six until 287,
    seven until 293.)

    Each executor runs the adapter's blocking call in a thread -- `roonapi` is
    a synchronous WebSocket client and the tool loop is the event loop the
    robot's turn runs on -- and returns `{"ok": false, "error": ...}` for any
    failure, so a Roon outage costs a refusal and never the turn.
    """

    async def _call(fn: Any, *args: Any, **kwargs: Any) -> Any:
        return await asyncio.to_thread(fn, *args, **kwargs)

    async def _reach() -> dict[str, Any] | None:
        """BRIEF 609: None when the route is up; else the plain refusal.

        His call waits on the route's own readiness (`wait_ready`, at most
        `REGISTER_WAIT_S`, and not when the next attempt is beyond it); the
        brain's own call (an inner-life pass's, under a deferrable scope)
        does not wait on a route that is down. An adapter without a link (a
        double) is up."""
        from ..gateway import deferrable

        wait = getattr(adapter, "wait_ready", None)
        if not callable(wait):
            return None
        own = deferrable.current() is not None and not deferrable.in_reply()
        state = await _call(wait, 0.0 if own else REGISTER_WAIT_S)
        if not isinstance(state, Mapping) or state.get("state") != LINK_UNLINKED:
            return None
        return _unreached(str(state.get("why") or ""))

    def _guarded(name: str, executor: Any) -> Any:
        """BRIEF 609 and decision 216: the readiness gate, then the call; under
        a deferrable scope (the brain's own call) the whole is tracked on it
        (`web.deferrable_read`), so a reply that becomes certain cancels it
        and its pass runs again after; his own call is the reply's and is
        never cancelled here."""
        from ..tools.web import deferrable_read

        async def guarded(args: Mapping[str, Any], ctx: ToolContext) -> Any:
            async def work() -> Any:
                try:
                    bad = await _reach()
                except Exception as exc:  # noqa: BLE001 - a refusal, never the turn
                    return _refusal(exc)
                return bad if bad is not None else await executor(args, ctx)

            return await deferrable_read(name, ctx, work, {"tool": name})

        return guarded

    async def _zone_for(name: str) -> tuple[str | None, dict[str, Any] | None]:
        names = await _call(adapter.zone_names)
        zone, err = resolve_zone(name, names)
        return ((zone, None) if zone else
                (None, {"ok": False, "reason": REASON_BAD_ZONE, "error": err}))

    async def roon_zones(args: Mapping[str, Any], ctx: ToolContext) -> Any:
        del args, ctx
        try:
            return {"ok": True, "zones": await _call(adapter.zones)}
        except Exception as exc:  # noqa: BLE001 - a refusal, never the turn
            return _refusal(exc)

    async def roon_now_playing(args: Mapping[str, Any], ctx: ToolContext) -> Any:
        del ctx
        try:
            zone, bad = await _zone_for(str(args.get("zone") or ""))
            if bad:
                return bad
            #: **318: THE LEVEL RIDES ALONG**, because the volume is part of
            #: what a zone is doing and nothing could read it before. It is
            #: `None` for a fixed-volume endpoint or a zone with no output --
            #: absent, not zero (`RoonAdapter.zone_volume`). A reader that
            #: cannot be told apart from a muted room is what the rule against
            #: a `getattr` default is about.
            #: THE LEVEL IS AN EXTRA AND NEVER THE SUBJECT, so its own
            #: failure cannot cost the answer: an endpoint whose volume read
            #: raises reports `None` -- absent -- while "what is playing"
            #: still answers. Before this guard an `AttributeError` on an
            #: older adapter refused the whole tool, which is how the arm in
            #: `test_roon_transport.py` found it.
            level: Any = None
            try:
                level = await _call(adapter.zone_volume, zone)
            except Exception as exc:  # noqa: BLE001 - the extra never costs the read
                log.info("roon: the volume of %s could not be read (%s)",
                         zone, type(exc).__name__)
            return {"ok": True, "zone": zone,
                    "playing": await _call(adapter.now_playing, zone),
                    "volume": level}
        except Exception as exc:  # noqa: BLE001
            return _refusal(exc)

    async def roon_search(args: Mapping[str, Any], ctx: ToolContext) -> Any:
        del ctx
        kind = str(args.get("type") or "")
        #: **287: THE MARKS ARE BUILT BEFORE THE FIRST CALL AND RIDE ON EVERY
        #: ANSWER THIS EXECUTOR GIVES**, the refusals included, so a census
        #: can tell a `timeout` that cost one reading from one that cost
        #: four, and an `ok` that needed a second reading from one that did
        #: not. One instance per call: see `BrowseMarks`.
        marks = BrowseMarks()
        if kind not in SEARCH_TYPES:
            return {"ok": False, "reason": REASON_BAD_TYPE,
                    "error": f"type must be one of {', '.join(SEARCH_TYPES)}",
                    **marks.row()}
        try:
            limit = max(1, min(int(args.get("limit") or SEARCH_LIMIT_DEFAULT),
                               SEARCH_LIMIT_MAX))
            #: **THE ZONE IS NAMED AND RESOLVED (221).** It was the first zone in
            #: the listing, which decides which outputs the results' play actions
            #: offer -- a positional pick, and the fault CLAUDE.md rates worse
            #: than a pattern.
            zone, bad = await _zone_for(str(args.get("zone") or ""))
            if bad:
                return {**bad, **marks.row()}
            found = await _call(adapter.search, zone, str(args.get("query") or ""),
                                kind, limit, marks=marks)
            return {"ok": True, "zone": zone, "type": kind, "results": found,
                    **marks.row()}
        except Exception as exc:  # noqa: BLE001
            return {**_refusal(exc), **marks.row()}

    async def roon_browse(args: Mapping[str, Any], ctx: ToolContext) -> Any:
        """**LOOK AT THE LIBRARY WITHOUT PLAYING IT.** Task 287.

        The tool the robot did not have on 2026-10-26, when two timed-out
        artist searches left `roon_play` as the only thing in the tree that
        walks a library path and it reached for that (results 286 section
        3.8). Read-only at the registry AND in the adapter: the walk refuses
        to enter anything whose hint would play.
        """
        del ctx
        marks = BrowseMarks()
        raw = args.get("path")
        if raw is None:
            raw = []
        if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
            return {"ok": False, "reason": REASON_BAD_PATH,
                    "error": "path must be a list of strings, or absent for "
                             "the top of the library",
                    **marks.row()}
        steps = [str(x) for x in raw]
        try:
            limit = max(1, min(int(args.get("limit") or BROWSE_LIST_DEFAULT),
                               BROWSE_LIST_MAX))
            zone, bad = await _zone_for(str(args.get("zone") or ""))
            if bad:
                return {**bad, **marks.row()}
            level = await _call(adapter.browse_path, zone, steps, limit,
                                marks=marks,
                                title_filter=str(args.get("filter") or ""),
                                start=max(0, int(args.get("start") or 0)))
            return {"ok": True, "zone": zone, **level, **marks.row()}
        except Exception as exc:  # noqa: BLE001 - a refusal, never the turn
            return {**_refusal(exc), **marks.row()}

    async def roon_play_music(args: Mapping[str, Any], ctx: ToolContext) -> Any:
        """**ONE CALL: FIND IT AND START IT.** Task 293, RRRobot's parity.

        The churn Ryan watched on 2026-10-26 was the two-tool shape doing its
        job: search, read, descend, act, each a round trip that can expire,
        around a key that can go stale between two of them. Nine calls, the
        cap spent, no music (results 290 sections 1.1 and 1.5). This is the
        whole walk in one browse session, and the reasons it can refuse are
        the same closed set the split tools answer with, plus the two this
        shape makes possible: `action_missing` and `play_unconfirmed`.
        """
        marks = BrowseMarks()
        kind = str(args.get("type") or "")
        if kind not in SEARCH_TYPES:
            return {"ok": False, "reason": REASON_BAD_TYPE,
                    "error": f"type must be one of {', '.join(SEARCH_TYPES)}",
                    **marks.row()}
        #: BRIEF 658: BOTH VERBS ARE VALIDATED HERE, AT THE BOUNDARY, AND A
        #: MALFORMED ONE IS REFUSED (the 400 of a tool), never coerced: a
        #: `"shuffle": "yes"` read for truth would shuffle on a string.
        raw_action = args.get("action", ACTION_PLAY_NOW)
        action = next((t for t in ACTION_TITLES_OBSERVED
                       if isinstance(raw_action, str)
                       and t.casefold() == raw_action.strip().casefold()), None)
        if action is None:
            return {"ok": False, "reason": REASON_BAD_ACTION,
                    "error": ("action must be one of "
                              f"{', '.join(ACTION_TITLES_OBSERVED)}"),
                    **marks.row()}
        shuffle = args.get(SHUFFLE_ARG, False)
        if not isinstance(shuffle, bool):
            return {"ok": False, "reason": REASON_BAD_SHUFFLE,
                    "error": "shuffle must be true or false",
                    **marks.row()}
        if shuffle and action != ACTION_PLAY_NOW:
            return {"ok": False, "reason": REASON_BAD_SHUFFLE,
                    "error": (f"shuffle cannot go with action {action!r}: "
                              "shuffle is its own verb"),
                    **marks.row()}
        try:
            zone, bad = await _zone_for(str(args.get("zone") or ""))
            if bad:
                return {**bad, **marks.row()}
            #: 658: the albums he has played, read only for the album leg.
            history: list[dict[str, Any]] = []
            store = getattr(ctx, "store", None)
            if (kind == "artist" and not shuffle and action == ACTION_PLAY_NOW
                    and store is not None):
                history = await _call(_albums_played, store)
            played = await _call(adapter.play_music, zone,
                                 str(args.get("query") or ""), kind, action,
                                 marks=marks, shuffle=shuffle,
                                 history=history)
            return {"ok": True, "zone": zone, "type": kind, **played,
                    **marks.row()}
        except Exception as exc:  # noqa: BLE001 - a refusal, never the turn
            return {**_refusal(exc), **marks.row()}

    async def roon_play(args: Mapping[str, Any], ctx: ToolContext) -> Any:
        """Play a KEY from `roon_search`, or a genuine browse path from the root.

        **EXACTLY ONE OF THE TWO, AND THE REFUSAL IS EXPLICIT.** The pre-221
        tool took `query` and `type` and built `[kind, query]` as if it were a
        path, so the model could never say what it meant and the core was asked
        for a path that does not exist. A key comes from a search the model has
        already seen the titles of, which is the only route on which it knows
        what it is about to play.

        **AND THE KEY WALK'S ROW NOW SAYS WHAT IT FIRED AND WHAT IT WAS
        OFFERED** (293's correction of 2026-10-29 04:28Z). This answer was
        `{ok, zone, played}`, so when row 1190 played the album `Harvest`
        through this tool, which action did it and what else that level held
        were written down nowhere -- which is the only reason an album's
        action titles are unrecorded today. `action_fired` and `offered`
        ride the marks row, and the marks row is not the object
        `sanitize_error` cuts at 200 characters.

        **THE PATH BRANCH CARRIES NO MARKS, ON PURPOSE.** `play_path` is not
        threaded with them, so merging a marks row there would publish
        `browse_calls: 0` for a walk that was never instrumented -- an
        absence printed as a measurement, which is the fault family this
        surface keeps paying for.
        """
        del ctx
        key = str(args.get("key") or "")
        path = args.get("path")
        if bool(key) == bool(path):
            return {"ok": False, "reason": REASON_KEY_OR_PATH,
                    "error": "give exactly one of key (from roon_search) or path "
                             "(a browse path from the root, e.g. "
                             "[\"Library\", \"Artists\", \"Neil Young\"])"}
        marks = BrowseMarks() if key else None
        row: dict[str, Any] = {}
        try:
            zone, bad = await _zone_for(str(args.get("zone") or ""))
            if bad:
                return bad
            if key:
                done = await _call(adapter.play_key, zone, key, marks=marks)
                row = marks.row() if marks is not None else {}
                what: Any = key
            else:
                if not isinstance(path, Sequence) or isinstance(path, (str, bytes)):
                    return {"ok": False, "reason": REASON_BAD_PATH,
                            "error": "path must be a list of strings"}
                steps = [str(x) for x in path]
                if not steps:
                    return {"ok": False, "reason": REASON_BAD_PATH,
                            "error": "path must not be empty"}
                done = await _call(adapter.play_path, zone, steps)
                what = steps
            return ({"ok": True, "zone": zone, "played": what, **row} if done
                    else {"ok": False, "reason": REASON_CORE_REFUSED,
                          "error": f"the core did not play {what!r} in {zone}",
                          **row})
        except Exception as exc:  # noqa: BLE001
            return {**_refusal(exc),
                    **(marks.row() if marks is not None else {})}

    async def roon_transport(args: Mapping[str, Any], ctx: ToolContext) -> Any:
        del ctx
        action = str(args.get("action") or "")
        if action not in TRANSPORT_ACTIONS:
            return {"ok": False, "reason": REASON_BAD_ACTION,
                    "error": f"action must be one of {', '.join(TRANSPORT_ACTIONS)}"}
        try:
            zone, bad = await _zone_for(str(args.get("zone") or ""))
            if bad:
                return bad
            done = await _call(adapter.transport, zone, action)
            return ({"ok": True, "zone": zone, "action": action} if done else
                    {"ok": False, "reason": REASON_CORE_REFUSED,
                     "error": f"the core refused {action} in {zone}"})
        except Exception as exc:  # noqa: BLE001
            return _refusal(exc)

    async def roon_volume(args: Mapping[str, Any], ctx: ToolContext) -> Any:
        try:
            percent = int(args.get("percent"))
        except (TypeError, ValueError):
            return {"ok": False, "reason": REASON_BAD_PERCENT,
                    "error": "percent must be a whole number"}
        #: THE CAP IS A REFUSAL, NOT A CLAMP. Clamping would answer "done" to
        #: a request it did not carry out, and the model would have no way to
        #: tell a loud room from a capped one.
        if not 0 <= percent <= volume_cap:
            return {"ok": False, "reason": REASON_OVER_CAP,
                    "error": f"percent must be between 0 and the cap {volume_cap}"}
        #: BRIEF 929: THE ROBOT'S OWN CALL IS HELD TO 10, a refusal and not a
        #: clamp for the cap's own reason; the registry's `tool_calls` row
        #: carries `own_over_cap`. His turn's number passes untouched. The
        #: one exemption is `_own_restore`: his level given back, once.
        own_over = percent > OWN_VOLUME_CAP and not his_turn(ctx)
        record: dict[str, Any] | None = None
        try:
            zone, bad = await _zone_for(str(args.get("zone") or ""))
            if bad:
                return bad
            if own_over:
                record, refused = await _own_restore(ctx, zone, percent)
                if refused is not None:
                    return refused
            done = await _call(adapter.volume, zone, percent)
            if done and record is not None:
                _restored(ctx, record, zone, percent)
            return ({"ok": True, "zone": zone, "percent": percent} if done else
                    {"ok": False, "reason": REASON_CORE_REFUSED,
                     "error": f"the core refused the volume in {zone}"})
        except Exception as exc:  # noqa: BLE001
            return _refusal(exc)

    async def _own_restore(ctx: Any, zone: str, percent: int
                           ) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        """BRIEF 929: an own call above 10 is allowed only as the restore its
        own record names. Returns (the record, None) to allow, or (None, the
        refusal). The record and the zone's state are read HERE, from the
        store and the core, never from the call's arguments."""
        from mind.common import read_state

        store = getattr(ctx, "store", None)
        rec = read_state(store, LEVEL_FOUND_STATE) if store is not None else None
        found = rec.get("found") if isinstance(rec, dict) else None
        if (not isinstance(found, (int, float)) or rec.get("restored_at")
                or str(rec.get("zone") or "").strip().lower() != zone.strip().lower()):
            return None, {"ok": False, "reason": REASON_OWN_OVER_CAP,
                          "error": f"the robot's own level is at most {OWN_VOLUME_CAP}"}
        if percent > int(found):
            return None, {"ok": False, "reason": REASON_RESTORE_ABOVE,
                          "error": f"a restore goes back to the level found, {int(found)}"}
        playing = await _call(adapter.now_playing, zone)
        state = str((playing or {}).get("state") or "") if isinstance(playing, Mapping) else ""
        if state in ("playing", "loading"):
            return None, {"ok": False, "reason": REASON_RESTORE_PLAYING,
                          "error": f"{zone} is still {state}; nothing restored"}
        return dict(rec), None

    def _restored(ctx: Any, rec: dict[str, Any], zone: str, percent: int) -> None:
        """Stamp the record spent and write the restore's own row."""
        from mind.common import write_state

        store = getattr(ctx, "store", None)
        if store is None:
            return
        write_state(store, LEVEL_FOUND_STATE, {**rec, "restored_at": time.time()},
                    writer=STORM_WRITER)
        try:
            store.append("ledger", {"source": STORM_SOURCE, "json": {
                "event": RESTORE_EVENT, "integration": NAME, "zone": zone,
                "from": rec.get("set"), "to": percent}}, writer=STORM_WRITER)
        except Exception:  # noqa: BLE001 - the level outranks its row
            log.warning("roon: the %s row could not be written", RESTORE_EVENT,
                        exc_info=True)

    def _tool(name: str, description: str, properties: dict[str, Any],
              required: list[str], executor: Any, *, read_only: bool) -> Tool:
        return Tool(
            name=name, description=description,
            parameters={"type": "object", "properties": properties,
                        "required": required, "additionalProperties": False},
            executor=_guarded(name, executor), timeout_s=NOW_TIMEOUT_S,
            family=FAMILY, read_only=read_only)

    zone_arg = {"type": "string", "description": "The zone's name, as Roon shows it."}
    return [
        #: **293: THE ONE-CALL PLAY IS DECLARED FIRST AND SAYS SO.** The
        #: order of this list is the order the model reads, and the churn
        #: 290 measured came from a tool list whose first music verb was a
        #: search. Each description below now says when its tool is the
        #: right one, and three of them point here.
        _tool("roon_play_music",
              "PLAY MUSIC. The one call for \"play X\": it searches, finds "
              "the first match and starts it, all in one go. Give the zone, "
              "what to play as a plain query (\"Ninajirachi\", \"Harvest "
              "Neil Young\"), and the type. It answers with the title and "
              "subtitle it chose, so say back what you started. It also "
              "answers with the action the core offered and this fired, and "
              "`say` is the words for it -- say that. Asked for an artist, "
              "it plays ONE of the artist's albums from track one (one he has "
              "played before, else a main album) and `say` names the album. "
              "shuffle is true ONLY when his words say shuffle or mix; radio "
              "(action Start Radio) only when he asks for radio or "
              "\"something like\" it. An artist with no albums is shuffled "
              "and `why` says so: tell him. Use this "
              "first and nearly always; roon_search and roon_play are for "
              "showing him a list and playing what he then picks. If it "
              "refuses, tell him what it said -- do not try a second route "
              "without saying so.",
              {"zone": zone_arg,
               "query": {"type": "string",
                         "description": "What to play, in plain words."},
               "type": {"type": "string", "enum": list(SEARCH_TYPES),
                        "description": "Which kind of thing to look for."},
               "action": {"type": "string",
                          "enum": list(ACTION_TITLES_OBSERVED),
                          "description": "What to do with it. Play Now "
                                         "unless he asked to queue it or "
                                         "for radio."},
               SHUFFLE_ARG: {"type": "boolean",
                             "description": "True only if he said shuffle "
                                            "or mix."}},
              ["zone", "query", "type"], roon_play_music, read_only=False),
        _tool("roon_zones", "List the music zones and what each is playing.",
              {}, [], roon_zones, read_only=True),
        _tool("roon_now_playing",
              "What is playing in one zone. Also the way to check after a "
              "play that was sent but not confirmed.",
              {"zone": zone_arg}, ["zone"], roon_now_playing, read_only=True),
        _tool("roon_search",
              "Search the music library and return what is there WITHOUT "
              "playing it -- for \"what do I have by X\". To just play "
              "something, use roon_play_music instead of searching first. "
              "Returns a key for each result; pass one to roon_play when he "
              "has picked from a list you showed him.",
              {"zone": zone_arg, "query": {"type": "string"},
               "type": {"type": "string", "enum": list(SEARCH_TYPES)},
               "limit": {"type": "integer", "minimum": 1,
                         "maximum": SEARCH_LIMIT_MAX}},
              ["zone", "query", "type"], roon_search, read_only=True),
        #: **287: THE READ TOOL, DECLARED BESIDE THE PLAY.** Its description
        #: is the one the model reads when a search fails, which is the
        #: moment it reached for `roon_play` instead (286 section 3.8), so it
        #: says what it is for in that moment and says plainly that it plays
        #: nothing.
        _tool("roon_browse",
              "Look through the music library WITHOUT playing anything. "
              "Give a browse path from the top, e.g. [\"Library\", "
              "\"Artists\"] or [\"Library\", \"Artists\", \"Neil Young\"]; "
              "leave path out for the top level. Returns the titles and "
              "subtitles at that level, how many there are in all, and a key "
              "per row that roon_play will accept. Use this to find your way "
              "when a search comes back empty or times out -- it cannot "
              "play, queue or change anything. `filter` narrows a long level "
              "to the titles containing a word and `start` skips ahead, so a "
              "level of three thousand artists need not be read from the "
              "top.",
              {"zone": zone_arg,
               "path": {"type": "array", "items": {"type": "string"},
                        "description": "A browse path from the top of the "
                                       "library. Absent or empty is the top."},
               "limit": {"type": "integer", "minimum": 1,
                         "maximum": BROWSE_LIST_MAX},
               "filter": {"type": "string",
                          "description": "Only titles containing this, "
                                         "ignoring case."},
               "start": {"type": "integer", "minimum": 0,
                         "description": "Skip this many rows of the level "
                                        "first."}},
              ["zone"], roon_browse, read_only=True),
        _tool("roon_play",
              "Play a result he has already been shown and picked, by its "
              "key from roon_search or roon_browse. For \"play X\" with no "
              "list in front of him, roon_play_music is the one call. A "
              "path given here PLAYS, it does not list. The answer's "
              "action_fired is the action the core actually offered and "
              "this fired: say it if it is not \"Play Now\".",
              {"zone": zone_arg,
               "key": {"type": "string",
                       "description": "A key from roon_search or roon_browse."},
               "path": {"type": "array", "items": {"type": "string"},
                        "description": "Instead of a key: a browse path from "
                                       "the root, e.g. [\"Library\", "
                                       "\"Artists\", \"Neil Young\"]. This "
                                       "PLAYS what it finds; roon_browse is "
                                       "the way to look at the same path."}},
              ["zone"], roon_play, read_only=False),
        _tool("roon_transport", "Pause, resume, stop or skip in a zone.",
              {"zone": zone_arg,
               "action": {"type": "string", "enum": list(TRANSPORT_ACTIONS)}},
              ["zone", "action"], roon_transport, read_only=False),
        _tool("roon_volume",
              f"Set a zone's volume, 0 to {volume_cap} percent.",
              {"zone": zone_arg,
               "percent": {"type": "integer", "minimum": 0, "maximum": volume_cap}},
              ["zone", "percent"], roon_volume, read_only=False),
    ]


def build_family(status: IntegrationStatus, address: str) -> list[Tool]:
    """`roon_status` ALONE, which is what an UNPAIRED core can honestly offer.

    Kept as its own builder rather than folded into the transport: the status
    tool is the thing the model has when the extension is not enabled, and it
    must say so rather than offering six tools that would all refuse.
    """

    async def roon_status(args: Mapping[str, Any], ctx: ToolContext) -> Any:
        del args, ctx
        return {
            "ok": True,
            "core": address,
            "reachable": bool(status.reachable),
            "since": status.since,
            "detail": status.detail,
            "note": (
                "The Roon core is reachable but this robot's Roon extension "
                "is not enabled, so it cannot play, pause or change anything. "
                "It is one click: Roon, Settings, Extensions, Enable. Say "
                "that rather than pretending to have done it."
            ),
        }

    return [
        Tool(
            name="roon_status",
            description=(
                "Check the music system (Roon). Returns whether the core is "
                "reachable and from when. It cannot play, pause or change "
                "anything yet."
            ),
            parameters={"type": "object", "properties": {}, "additionalProperties": False},
            executor=roon_status,
            timeout_s=2.0,
            family=FAMILY,
            read_only=True,
        )
    ]


def build(
    env: IntegrationEnv,
    *,
    timeout_s: float = PROBE_TIMEOUT_S,
    connect: Any = None,
    adapter: Any = None,
    store: Any = None,
    clients: Any = None,
) -> Integration:
    """The integration, real or address-less.

    `store` is 292's: the storm detector's one countable row has nowhere else
    to go, and the integration is the only object on this path that both the
    probe and the supervisor's store reach. `clients` is the holder, module
    singleton by default, a test's own otherwise.
    """
    core = env.get("ROON_CORE")
    if not core:

        async def absent() -> ProbeOutcome:
            return ProbeOutcome(
                ok=False,
                detail=f"ROON_CORE missing from {env.path}",
                error="core address absent",
            )

        return Integration(
            name=NAME, probe=absent, families={}, unavailable_line=UNAVAILABLE_LINE
        )

    host, port = split_core(core)
    probe = RoonProbe(host, port, timeout_s=timeout_s, connect=connect)
    held = clients if clients is not None else CLIENTS

    async def probe_and_sweep() -> ProbeOutcome:
        """The reachability probe, then 292's storm sweep.

        **THE SWEEP RIDES THE PROBE BECAUSE THE PROBE IS THE HEARTBEAT THIS
        INTEGRATION ALREADY HAS** -- every 600 s at the backoff's maximum,
        which is also the interval the leak accrued on. It runs after the
        probe and never changes its outcome: a detector that can fail a
        probe is a detector that can take the music away.
        """
        outcome = await probe()
        with contextlib.suppress(Exception):
            held.sweep(store=store, status=integration.status)
        return outcome

    async def _aclose() -> None:
        """Stop the clients at shutdown rather than leaving threads behind."""
        with contextlib.suppress(Exception):
            held.close_all()

    integration = Integration(
        name=NAME,
        probe=probe_and_sweep,
        unavailable_line=UNAVAILABLE_LINE,
        aclose=_aclose,
    )

    path = token_path(env)
    cap = _volume_cap(env)

    def _family() -> list[Tool]:
        """**THE PAIRED STATE IS READ AT BUILD TIME, NOT CACHED AT IMPORT.**

        The token file appears when gx10-1 runs the pairing script and Ryan
        clicks Enable, which happens while the brain is already running. A
        paired state decided once at startup would leave the robot mute until
        the next restart for a click that had already happened; the family
        builder runs on every probe, so the transport arrives on the first
        probe after the click.
        """
        token = read_token(path)
        if not token:
            integration.status.detail = UNPAIRED_DETAIL
            integration.status.line = UNPAIRED_LINE
            return build_family(integration.status, probe.address)
        #: 292: THE HOLDER, NOT A NEW ADAPTER. This line read `adapter or
        #: RoonAdapter(host, port, token)`, so every registration of the
        #: family built a client and abandoned the one before it.
        built = adapter if adapter is not None else held.get(host, port, token)
        return build_transport(integration.status, probe.address, built,
                               volume_cap=cap)

    integration.families = {FAMILY: _family}
    integration.status.family = FAMILY
    #: THE ADDRESS, NEVER THE TOKEN, AND NOT THE TOKEN'S PATH EITHER: a path
    #: is not a secret but it is a map to one, and this line is in a log file
    #: that is read by eye.
    log.info("integrations: roon core at %s, token file %s",
             sanitize_error(probe.address), "set" if path else "unset")
    return integration


def _volume_cap(env: IntegrationEnv | None) -> int:
    """`ROON_VOLUME_CAP`, or the conservative default. A bad value is the default.

    An unparseable cap must not read as "no cap": a knob whose typo opens the
    guard is the `_flag` denylist fault, and this one fails SHUT.
    """
    raw = (env.get(VOLUME_CAP_KEY) if env is not None else None) or ""
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        return VOLUME_CAP_DEFAULT
    return value if 1 <= value <= 100 else VOLUME_CAP_DEFAULT


__all__ = [
    "LINK_LINKED",
    "LINK_STATES",
    "LINK_UNAUTHORISED",
    "LINK_UNLINKED",
    "LinkError",
    "MusicLink",
    "REGISTER_WAIT_S",
    "zone_row",
    "BROWSE_ABANDONED",
    "CLIENTS",
    "RECONNECT_PERIOD_S",
    "RoonClients",
    "SOCKET_WATCH",
    "STORM_ACTION_HALTED",
    "STORM_ACTION_REBUILT",
    "STORM_ACTIVE",
    "STORM_EVENT",
    "STORM_HALTED_DETAIL",
    "STORM_HALTED_LINE",
    "STORM_HOLD_S",
    "STORM_NOT_APPLICABLE",
    "STORM_OK",
    "STORM_RECONNECTS",
    "STORM_SOURCE",
    "STORM_STATES",
    "STORM_UNREADABLE",
    "STORM_WINDOW_S",
    "STORM_WRITER",
    "SocketWatch",
    "BROWSE_ANSWERED",
    "BROWSE_ATTEMPTS",
    "BROWSE_CEILING_S",
    "BROWSE_LIST_DEFAULT",
    "BROWSE_LIST_MAX",
    "BROWSE_POLL_S",
    "BROWSE_RETRIED",
    "BROWSE_STATES",
    "BrowseMarks",
    "PLAYING_HINTS",
    "ReadOnlyBrowseError",
    "read_twice",
    "ACTION_CONFIRMED",
    "ACTION_PLAY_NOW",
    "ACTION_STATES",
    "ACTION_TITLES_OBSERVED",
    "ACTION_UNCONFIRMED",
    "ActionMissingError",
    "PLAY_DESCENT_MAX",
    "PlayUnconfirmedError",
    "REASON_ACTION_MISSING",
    "REASON_PLAY_UNCONFIRMED",
    "REASON_UNREACHABLE",
    "OUTAGE_HL_S",
    "OUTAGE_W",
    "OUTAGE_WARN",
    "RETRY_S",
    "RoonOutage",
    "STARTING_WHY",
    "paced_api_class",
    "outage_of",
    "socket_error_why",
    "UNCONFIRMED_LINE",
    "VOLUME_DEFAULTS_OBSERVED",
    "ZONES_OBSERVED",
    "fire_action",
    "now_playing_source",
    "write_token",
    "token_path",
    "resolve_zone",
    "read_token",
    "build_transport",
    "adapter_now_playing",
    "RoonAdapter",
    "VOLUME_CAP_KEY",
    "VOLUME_CAP_DEFAULT",
    "OWN_VOLUME_CAP",
    "LEVEL_FOUND_STATE",
    "RESTORE_EVENT",
    "REASON_RESTORE_PLAYING",
    "REASON_RESTORE_ABOVE",
    "REASON_OWN_OVER_CAP",
    "HIS_SOURCES",
    "his_turn",
    "UNPAIRED_LINE",
    "UNPAIRED_DETAIL",
    "TRANSPORT_ACTIONS",
    "TOKEN_FILE_KEY",
    "SEARCH_TYPES",
    "SEARCH_LIMIT_MAX",
    "SEARCH_LIMIT_DEFAULT",
    "EXTENSION_INFO",
    "DEFAULT_PORT",
    "FAMILY",
    "MUSIC_ZONE_KEY",
    "NAME",
    "NOT_BUILT",
    "NOW_TIMEOUT_S",
    "UNAVAILABLE_LINE",
    "ZONE_ANY",
    "ZONE_DEFAULT",
    "RoonNowPlaying",
    "RoonProbe",
    "build",
    "build_family",
    "now_playing",
    "split_core",
    "stub_now_playing",
]
