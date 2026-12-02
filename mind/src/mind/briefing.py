"""The briefing summary: a fresh cache or "no news today", and nothing between.

`docs/rules/mind-faculties.md` s21 is the pair of jobs. The **fetch** half
(`update-cache.py`, job `briefing-fetch`, `0 6,9,12,15,18,21`) is the brain's
-- it is a network job and it belongs with the integration whose reachability
it consults (`brain/integrations/briefing.py`, task 12 Part D). The
**summarize** half is here, because it is a model call the night owns:

* **Input**: `cache/all_items.json`, items with score > 0, top 30; exit 1 with
  no write if the file is missing (`briefing-summarize.py:36,275-280`).
* **Digest**: POST text to `/v1/complete` with model `claude-sonnet-4-6`
  (overridden to the one-shot tier), timeout 60; the prompt asks for 5-7
  stories, an opener and `## Highlights`; writes `briefing/today.md`; on
  failure writes a sentinel "digest model unavailable" and records health
  `briefing_digest` false (`briefing-summarize.py:40-41,198-259`).
* **Prune**: cluster files older than 7 days deleted, `today.md` kept
  (`briefing-summarize.py:39,262-271`).

and one recorded gap, D10, which is what this module is for:

> **"Briefing summarize writes 'no news today' when there is no fresh cache."**
> Today a missing cache exits 1 with no write, a stale cache is used as-is, and
> only a model failure writes a sentinel
> (`briefing-summarize.py:246-253,275-277`).

`REWRITE-PLAN.md` 6.4: "The briefing summarize job runs on Tier A at priority 2
when there is a fresh cache and writes 'no news today' otherwise." Three
outcomes, then, and each is a *written* one -- the whole point of D10 is that
an absent briefing must be a fact in the store rather than a job that exited 1
and left yesterday's file in place:

| the cache is | what is written to `state.mind.briefing.today` |
|---|---|
| fresh, with items | the model's summary: an opener and `## Highlights` |
| absent, empty or stale | `no news today` |
| fresh, but the call failed | `digest model unavailable` (s21's own sentinel) |

**Why the summary is not "the last briefing file".** `mind/becoming.py`'s
`_news_lines` (s20's News row) reads this row's `headlines` field (BRIEF 415:
the cache's feed headlines, never a line of `today`, the model's prose).
A stale cache summarised as if it were fresh puts yesterday's headlines into
today's memory, under today's date, in the robot's own voice. "no news today"
is the honest line, and it is the one 6.4 asks for.

Freshness
---------
`FRESH_S` is **new design**: s26 records that no freshness rule exists in
RRRobot ("A 'no news today' output in briefing-summarize" is *Not found*), so
the number has to be derived rather than carried, and here is the derivation.

The port's fetch runs on `17 */3 * * *` (`brain/integrations/briefing.py`,
`FETCH_CRON`), so the newest cache the window can ever see is the 23:17 one:
the window opens at 01:45, before that night's 02:17 fetch. One cadence (3 h)
would therefore call a *perfectly normal* night stale. Two cadences means at
least one whole fetch produced nothing -- the box was offline, or every source
refused -- and that is exactly when there is no news to speak of. Six hours it
is, and it sits far below the scheduler's own `after:` staleness bound of 26 h
(s1, `scheduler.py:35`), so a two-day-old cache can never read as news.

The knob is `BRAIN_BRIEFING_FRESH_S`, read by the brain and passed in; the
faculty itself takes it as an argument so a test states it.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from datetime import date as _date
from typing import Any
from urllib.parse import urlsplit as _urlsplit

from .common import (
    StoreLike,
    append_ledger,
    epoch,
    truncate,
    write_state,
)

log = logging.getLogger("mind.briefing")

WRITER = "mind.briefing"

#: `brain/integrations/briefing.py` writes it; `docs/contracts/store.md`,
#: "`state.briefing.cache`". Not under the `mind.` prefix: it is the
#: integration's row, and this faculty is its reader.
CACHE_STATE = "briefing.cache"

#: The row this faculty owns. Its `today` field is named for the file it
#: replaces (`briefing/today.md`); `mind/becoming.py`'s `_news_lines` reads
#: its `headlines` field for s20's News row (BRIEF 415), never `today`.
BRIEFING_STATE = "mind.briefing"

#: See the module docstring: two fetch cadences of `FETCH_CRON` (`17 */3`).
FRESH_S = 6 * 3600.0

#: **THERE IS NO CAP HERE ANY MORE** (Ryan, 2026-10-17 06:3xZ, RYAN-DECISIONS
#: 91, verbatim: *"We decided on top 5 from each source, no 30 story cap was
#: mentioned. Remove the cap."*). `ITEM_LIMIT = 30` stood here, inherited from
#: s21's "items with score > 0, top 30" -- and the port carries NO SCORE
#: (`NOT_CARRIED`), so what survived of that rule was a cap over an UNRANKED
#: list, which is not a top of anything.
#:
#: WHAT IT COST, measured on the live row (results 170's table, gx10-1's
#: 05:5xZ read): the fetch keeps five per source and the cache held 86
#: headlines over eighteen feeds, `items()` returned the first 30 IN SOURCE
#: ORDER, and source order is the env var's order, so the model only ever saw
#: the first six feeds -- the news ones. The music reviews, the hockey
#: subreddit, Ars Technica and both local papers reached the cache every three
#: hours and never reached a prompt. Results 175 said "every source that
#: answers reaches the summary"; it reaches the CACHE. Results 170 found this
#: truncation at the FETCH and decision 72 moved it one stage downstream,
#: where the sentence that declared it gone did not look.
#:
#: THE FETCH'S FIVE PER SOURCE IS THE ONLY CAP, and `MAX_ITEMS` stays the
#: fetch's own safety bound on a `state` row that is rewritten whole. A cap
#: here in LIST ORDER is the defect; a cap here round-robin was considered and
#: Ryan ruled it out too. If the prompt ever outgrows the deadlines, that is
#: REPORTED and not answered with a cap (results 216 section 3 reads the size
#: against both).

# ------------------------------------------------------- what a feed is ABOUT
#
# TASK 216. Ryan, 2026-10-17 06:18Z, verbatim: *"the robot only seems to see
# some news headlines, but I thought there was a variety of sources such as
# much reviews and hocket reddits"*. Removing the cap above puts every cached
# headline in the prompt; it does not make the model ASK for a spread, and a
# model told to pick "the news that matters most" picks news from a list that
# is mostly news. So the prompt names the kinds and groups the headlines under
# them, and that needs each headline to know what it is about.

TOPIC_OTHER = "other"
TOPIC_WEATHER = "weather"

#: The scheme the weather source uses instead of a host, and the one token
#: `integrations/briefing.py`'s `WEATHER_PREFIX` is built from. It is not
#: imported across the package boundary (brain imports mind only inside
#: functions, and a module-level import here would be a new hard dependency at
#: fetch-import time); the two are held equal by a test instead, which is this
#: repo's sanctioned shape for a fact two packages must agree on --
#: `brain/row_keys.py` and `perception/row_keys.py` are the precedent.
WEATHER_SCHEME = "weather"

#: **ONE OWNER, BOTH READERS.** The fetch stamps a topic onto every item and
#: this module groups by it; a second table in the other package is the
#: two-spellings fault on a mapping whose whole job is agreement (the 183
#: `REFLECTIVE_SOURCES` lesson). It lives HERE because `brain` imports `mind`
#: and not the other way about.
TOPIC_BY_HOST: dict[str, str] = {
    "www.cbc.ca": "news",
    "feeds.bbci.co.uk": "world news",
    "dailyhive.com": "local news",
    "www.saanichnews.com": "local news",
    "www.timescolonist.com": "local news",
    "www.victoriabuzz.com": "local news",
    "cheknews.ca": "local news",
    "pitchfork.com": "music",
    "stereogum.com": "music",
    "feeds.arstechnica.com": "technology",
}

#: **THE HOSTS THAT CARRY SEVERAL KINDS UNDER ONE NAME, which is why a
#: host-keyed table alone could not do this job.** Brief 216 asked for a
#: host-to-kind table built from "the eighteen hosts in results 170's table";
#: that table has eighteen POSITIONS and ELEVEN distinct hosts, and four of
#: those positions are `www.reddit.com` carrying FOUR different kinds
#: (results 175:60-63): `/r/canucks/` hockey, `/r/Music/` music,
#: `/r/technology/` technology, `/r/VictoriaBC/` local. Keyed on the host
#: alone, Ryan's hockey feed -- one of the two kinds he said he never sees --
#: is indistinguishable from his music one.
#:
#: The item's stored `source` is `scheme://host` and nothing else
#: (`integrations/briefing.py:434-440`), so the subreddit is DESTROYED AT THE
#: FETCH and no reader downstream can recover it. That is why the topic is
#: derived from the FEED URL at the fetch, where the path still exists, and
#: carried on the row.
TOPIC_BY_SUBREDDIT: dict[str, str] = {
    "canucks": "hockey",
    "music": "music",
    "technology": "technology",
    "victoriabc": "local news",
}


def feed_topic(url: str) -> str:
    """What a FEED URL is about. Called at the fetch, never downstream.

    Read the whole URL, because the path is the discriminating part for the
    one host that multiplexes and is gone by the time an item is stored.

    An unknown host is `other` and is NEVER DROPPED: a source nobody has
    classified still reaches the model under a heading that says so, which is
    the opposite of what the cap did. A new feed in Ryan's env therefore
    appears in the briefing the day he adds it, labelled honestly, rather than
    waiting for this table to learn about it.
    """
    raw = str(url or "").strip()
    try:
        parts = _urlsplit(raw)
    except ValueError:
        return TOPIC_OTHER
    if parts.scheme.lower() == WEATHER_SCHEME:
        #: BY ITS SCHEME, not by a `startswith` on a prefix string: the
        #: weather source is `weather:s0000775` and has no host at all, so it
        #: would otherwise fall to `other` -- a real kind reading as an
        #: unclassified one.
        return TOPIC_WEATHER
    host = (parts.hostname or "").lower()
    if not host:
        #: A bare `weather:s0000775`-shaped source with another scheme, or a
        #: string that is not a URL at all. `other`, never an exception: this
        #: runs inside a fetch whose failure mode must be a recorded row.
        return TOPIC_OTHER
    if host == "www.reddit.com":
        for piece in parts.path.strip("/").split("/"):
            found = TOPIC_BY_SUBREDDIT.get(piece.lower())
            if found:
                return found
        return TOPIC_OTHER
    return TOPIC_BY_HOST.get(host, TOPIC_OTHER)


def topic_of(raw: Mapping[str, Any]) -> str:
    """A cached item's topic: the one the fetch stamped, else from its host.

    **THE FALLBACK IS FOR ROWS WRITTEN BEFORE 216 LANDED**, which is every row
    in the cache at the moment it lands and every row until the next fetch.
    Without it the first briefing after the publish would group all 86
    headlines under `other`, which is the fix reading exactly like the defect.
    It cannot recover a subreddit -- the host is all those rows kept -- and
    that is stated rather than hidden: a reddit row written before this lands
    reads `other` until the next fetch rewrites the cache, at most three hours
    later.
    """
    carried = str(raw.get("topic") or "").strip()
    if carried:
        return carried
    return feed_topic(str(raw.get("source") or ""))


#: s21: "the prompt asks for 5-7 stories, opener + `## Highlights`".
STORIES_MIN = 5
STORIES_MAX = 7
HIGHLIGHTS = "## Highlights"

#: s21: "POST text to `/v1/complete` ... timeout 60".
MODEL_TIMEOUT_S = 60.0

#: 6.4 as corrected. The only new string in this module, and the one D10 asks
#: for. Lower case because it is a *line of the digest*, not a heading.
NO_NEWS = "no news today"

#: s21, verbatim: "on failure writes a sentinel 'digest model unavailable' and
#: records health `briefing_digest` false". The reason it is written at all
#: rather than left silent is recorded in the same file
#: (`briefing-summarize.py:20-21`): "silence is exactly what hid the
#: system-cron keychain bug".
SENTINEL = "digest model unavailable"
HEALTH_KEY = "briefing_digest"

#: How much of the summary is kept. s20 reads the *last* 800 characters of
#: `briefing/today.md` for the digest's News row; a summary far longer than
#: that is a summary whose top the digest would never see.
SUMMARY_CHARS = 4000

#: The longest headline carried into the prompt. A feed title is a stranger's
#: string on its way into a model call.
ITEM_CHARS = 300

#: Model-free work is milliseconds; the call is capped at `MODEL_TIMEOUT_S`.
#: The faculty's own timeout is that plus the read and the two writes.
FACULTY_TIMEOUT_S = 120.0

#: Not carried, and why. s21's clustering constants -- token Jaccard >= 0.18,
#: singleton score >= 1.2 (`briefing-summarize.py:37-38,124-195`) -- and the
#: `PRUNE_DAYS = 7` cluster-file sweep (`:39,262-271`) all operate on a
#: **scored** `all_items.json` produced by `update-cache.py`, whose scoring the
#: extraction did not table, and on a `briefing/` directory of per-cluster
#: markdown files that the port does not have (its cache is one `state` row,
#: replaced whole by each fetch, and there is nothing to prune). Carrying a
#: threshold without the score it thresholds would be inventing the score. The
#: port dedupes identical headlines instead, which is the part of clustering
#: that survives without a score, and s21's other three constants are recorded
#: here as deliberately absent.
NOT_CARRIED = ("JACCARD_MIN 0.18", "SINGLETON_SCORE_MIN 1.2", "PRUNE_DAYS 7")


# ---------------------------------------------------------------- the cache


def cache(store: StoreLike) -> dict[str, Any]:
    """`state.briefing.cache` as a dict. `{}` when the fetch has never run."""
    try:
        row = store.get("state", CACHE_STATE)
    except Exception:  # noqa: BLE001 - a reader never kills the night
        log.warning("briefing: %s could not be read", CACHE_STATE, exc_info=True)
        return {}
    payload = (row or {}).get("json")
    return dict(payload) if isinstance(payload, Mapping) else {}


def age_s(record: Mapping[str, Any], now: float) -> float | None:
    """Seconds since `fetched_at`, or None if the cache has no stamp."""
    at = epoch(record.get("fetched_at"))
    return None if at is None else max(0.0, now - at)


def fresh(record: Mapping[str, Any], now: float, *, fresh_s: float = FRESH_S) -> bool:
    """Is there a cache young enough to summarise, with something in it?

    Three ways to be unfresh, and they are one predicate on purpose: a cache
    with no stamp, a cache older than `fresh_s`, and a cache with no items are
    all "there is nothing to say today", and D10's correction is that all three
    write the same honest line.
    """
    if not record or not items(record):
        return False
    age = age_s(record, now)
    return age is not None and age <= fresh_s


def items(record: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The cache's items, deduped by headline, newest source order preserved.

    s21 takes "items with score > 0, top 30" from a scored file; the port's
    fetch carries no score (`NOT_CARRIED`), so what was left of that rule was a
    cap over an unranked list and the dedupe. **THE CAP IS GONE** (Ryan,
    RYAN-DECISIONS 91; the constant's own comment has the measurement). The
    dedupe stays and is the whole of what is left: two feeds carrying the same
    wire story should not become two stories.
    """
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for raw in record.get("items") or ():
        if not isinstance(raw, Mapping):
            continue
        title = truncate(raw.get("title") or "", ITEM_CHARS).strip()
        if not title:
            continue
        key = " ".join(title.lower().split())
        if key in seen:
            continue
        seen.add(key)
        out.append({"title": title,
                    "source": str(raw.get("source") or ""),
                    "topic": topic_of(raw),
                    #: BRIEF 415: the fetch's own `kind`, so the News row can
                    #: tell the weather item (`kind: weather`, source
                    #: `environment-canada`, topic `other`) from a headline.
                    "kind": str(raw.get("kind") or "")})
    return out


# --------------------------------------------------------------- the prompt


#: TASK 223. The bounds on the interest frame, and the reasons they are these.
#:
#: `FRAME_LINE_CHARS` is one line's ceiling: a fact or a thread title is a
#: phrase, and anything longer is a paragraph that has wandered into a list.
#: `FRAME_MAX_LINES` is the block's, chosen so the frame cannot come to
#: outweigh the headlines it is meant to select FROM -- the summary's own list
#: is eighteen feeds deep and a frame longer than it would make the model
#: write about him instead of about the day.
FRAME_LINE_CHARS = 160
FRAME_MAX_LINES = 14
#: What the block says when the robot has learned nothing yet. HONEST, and
#: never an invented interest: on day one of a fresh store every surface below
#: is empty, and a frame that made something up would be indistinguishable in
#: the prompt from one that knew him.
FRAME_EMPTY_LINE = "I do not know his interests yet."


def _frame_line(prefix: str, text: Any) -> str | None:
    """One bounded line, or None when there is nothing to say."""
    body = " ".join(str(text or "").split())
    if not body:
        return None
    return truncate(f"{prefix}{body}", FRAME_LINE_CHARS)


def interest_frame(store: StoreLike, *, now: float,
                   target_date: _date) -> tuple[list[str], dict[str, Any]]:
    """What the robot has learned of him, as first-person lines for the prompt.

    Returns `(lines, provenance)`. **The LINES carry his subjects and the
    robot's notes about him and go only into the prompt**, which is rendered
    on the local engine his own turns go to. The PROVENANCE is counts and
    names of surfaces -- never text -- and is the only half that may reach a
    row, a log or a results file (task 223 step 1).

    **EVERY SURFACE IS READ THROUGH ITS OWN READER**, never a second spelling
    of a key: `people.load`, `digest.Digest.of`, `becoming`'s own
    `mind.episodic` row, and `residents.live_arms`. A reader that re-spelled
    one of these would be the invented-shape fault at four seams at once.

    **THE ORDER IS THE PRIORITY WHEN THE BLOCK IS FULL**, most durable first:

    1. what he has said he cares about and how he likes things done (the
       people record's summary and facts) -- the longest-lived and the most
       certainly his;
    2. what the last digest found (themes, and its note about him) -- recent
       and already distilled;
    3. what has been going on lately (episodic `lately` and open threads);
    4. what the robot is wondering about him (open curiosity arms) -- LAST
       deliberately, because these are the robot's own questions rather than
       anything he said, and they are the lines a thin store fills up with.

    The curiosity arms are the one surface whose KEYS embed his subjects, so
    they are read through `live_arms` and their payload fields are used; the
    keys themselves are never rendered, logged or counted by anything but
    their prefix.

    Never raises: a briefing without a frame is a briefing; a briefing that
    does not run is a morning without one.
    """
    lines: list[str] = []
    had: list[str] = []

    def take(surface: str, produced: list[str | None]) -> None:
        """Append what fits, and record the surface ONLY if something did.

        THE ORDER OF THESE TWO MATTERS AND THE FIRST CUT HAD IT WRONG. It
        added the surface to `had` as soon as the surface produced any line,
        before the bound was applied, so a surface whose every line was
        dropped for want of room still appeared in the row's `surfaces` --
        provenance claiming content reached the prompt when none of it did.
        A reader of the row would have seen four surfaces behind a block that
        carried two. Found by the ordering arm, not by reading the line.
        """
        added = 0
        for line in produced:
            if not line:
                continue
            if len(lines) >= FRAME_MAX_LINES:
                break
            lines.append(line)
            added += 1
        if added:
            had.append(surface)

    try:
        from . import digest as digest_mod
        from . import people as people_mod
        from . import residents as residents_mod
        from .common import read_state

        try:
            record = (people_mod.load(store).get("people") or {}).get(
                people_mod.PRIMARY) or {}
        except Exception:  # noqa: BLE001
            record = {}
        take("people", [
            _frame_line("What I know of him: ", record.get("summary")),
            *[_frame_line("He has told me: ", f.get("text")
                          if isinstance(f, Mapping) else f)
              for f in (record.get("facts") or ())],
            *[_frame_line("I have noticed: ", n.get("text")
                          if isinstance(n, Mapping) else n)
              for n in (record.get("notes") or ())],
        ])

        #: **TASK 238: THE NEWEST DIGEST, WHATEVER ITS AGE.** RYAN-DECISIONS 96,
        #: verbatim: "the last successful is fine, no matter how old. I might go
        #: on vacation for a week, that doesn't mean what's there is wrong."
        #:
        #: This read `Digest.of(store, None, target_date)`, whose date guard is
        #: correct for the seven nightly legs integrating ONE day and wrong here:
        #: on any morning whose nightly failed, the frame's richest surface
        #: vanished in silence and the block filled from the people record alone
        #: (results 223 section 7, measured 2026-10-17 to 19). `Digest.newest`
        #: is a SEPARATE entry point rather than a loosened guard, because both
        #: questions are live and the legs still need theirs.
        try:
            day = digest_mod.Digest.newest(store)
        except Exception:  # noqa: BLE001
            day = None
        if day is not None:
            notes = [p.get("note") for p in (day.people or ())
                     if isinstance(p, Mapping)
                     and str(p.get("name") or "").lower().startswith(
                         people_mod.PRIMARY)]
            #: THE DATE TRAVELS WITH WHAT IT PRODUCED. Without it a seven-day-old
            #: theme reads to the model as last night's, which is the stale-row
            #: fault 230 fixed in the room block -- a true statement about an
            #: earlier instant, served as a statement about now. "last night"
            #: only when it IS last night.
            target = (target_date.isoformat() if hasattr(target_date, "isoformat")
                      else str(target_date))
            when = "last night" if day.date == target else f"on {day.date}"
            take("digest", [
                *[_frame_line(f"Lately it has been about ({when}): ", t)
                  for t in (day.themes or ())],
                *[_frame_line(f"About him {when}: ", n) for n in notes],
            ])

        episodic = read_state(store, "mind.episodic") or {}
        if isinstance(episodic, Mapping):
            threads = [t.get("title") for t in (episodic.get("threads") or {}).values()
                       if isinstance(t, Mapping)
                       and t.get("status") in ("open", "developing")]
            take("episodic", [
                _frame_line("Lately: ", episodic.get("lately")),
                *[_frame_line("Still going: ", t) for t in threads],
            ])

        try:
            arms = residents_mod.live_arms(store, "", float(now))
        except Exception:  # noqa: BLE001
            arms = []
        take("curiosity", [
            _frame_line("I have been wondering: ",
                        row.get("question") or row.get("topic"))
            for _key, row in arms if isinstance(row, Mapping)
        ])
    except Exception as exc:  # noqa: BLE001 - a frame never costs the briefing
        log.warning("briefing: the interest frame could not be built: %s: %s",
                    type(exc).__name__, exc)

    if not lines:
        lines = [FRAME_EMPTY_LINE]
        had = []
    provenance = {
        "surfaces": had,
        "lines": len(lines),
        "chars": sum(len(line) for line in lines),
        "known": bool(had),
    }
    return lines, provenance


#: BRIEF 730 (planning's FEED rulings (3)): THE FETCH'S SUMMARISE RELATES A
#: STORY TO HIM ONLY BY THE FRAME. With `relate`, the clause on why a story is
#: for him is asked only where it plainly touches a line of the frame, and
#: nothing of him otherwise: that clause is what ranks a story first in
#: `mind.feed`, and there is no other judge.
RELATE_LINE = (
    "Where a story plainly touches something on the list of what you have "
    "learned of him, say which in one clause; where it does not, say nothing "
    "of him.")
_WHY_FOR_HIM = (" and when a story is chosen for a reason the headline does "
                "not show, say in a clause why it is for him.")


def prompt(rows: Sequence[Mapping[str, Any]], target_date: _date,
           *, persona: str = "", frame: Sequence[str] = (),
           relate: bool = False) -> list[dict[str, str]]:
    """s21's prompt: 5-7 stories, an opener, then `## Highlights`.

    The register is the persona's -- the brief names the persona files as "the
    anchor for the summary's register" -- and when they are placeholders the
    faculty says so in its outcome rather than pretending
    (`mind/becoming.py`'s `persona_note`).
    """
    grouped = group_by_topic(rows)
    kinds = list(grouped)
    system = (
        #: **"THE HOUSEHOLD'S BRIEFING", NOT "THE NEWS BRIEFING"** (216). It
        #: read "You are writing the news briefing ... pick the stories that
        #: matter most", and a model told that, handed a list that is mostly
        #: news, picks news -- which is what Ryan saw even on the days the
        #: music and hockey headlines were in the list. The cap removal puts
        #: every source in the prompt; this is what makes the model LOOK at
        #: them.
        "You are writing the briefing the household hears in the morning. "
        "It is not a news bulletin: it covers whatever the day's sources "
        "carry.\n"
        f"The headlines below are grouped under {len(kinds)} heading(s): "
        + ", ".join(kinds) + ".\n"
        #: **TASK 223, RYAN-DECISIONS 91.** His word: "5 stories is a good
        #: guide, but the robot should be directed to base the choices by
        #: things it thinks I would like or be interested in based on what
        #: it's learned of my personality or recent conversations."
        #:
        #: THE ONE-PER-HEADING FLOOR IS GONE. It read "take AT LEAST ONE from
        #: every heading that has a headline under it, even when its day is
        #: quiet -- a heading with nothing worth a paragraph gets a sentence,
        #: not silence", which is COVERAGE as the rule. His ruling replaces
        #: coverage with his interest, and the two cannot both bind: a floor
        #: that guarantees every heading a story is a floor that spends his
        #: five on headings he does not care about. The grouping stays, as
        #: context for the model; only the obligation goes.
        f"Pick about {STORIES_MIN} stories from across those headings -- "
        "fewer when the list is thin -- judged by what HE would most want to "
        "hear, given what you have learned of him below. A heading with "
        "nothing he would care about is left out; there is no obligation to "
        "cover every heading.\n"
        "Open with one or two plain sentences saying what the day looks like, "
        f"then a line reading exactly '{HIGHLIGHTS}', then one short paragraph "
        "per story. Say which heading a story came from when it is not "
        "obvious," + (" and no more.\n" + RELATE_LINE if relate and frame
                      else _WHY_FOR_HIM) + "\n"
        "Use only what is in the list. Do not invent a detail, a number or a "
        "name that is not there, and do not pad the list to reach a count: "
        f"fewer than {STORIES_MIN} stories is right when the list is thin."
    )
    if frame:
        #: In the SYSTEM position beside the persona: this is standing
        #: knowledge about the listener, not part of today's headlines, and a
        #: model handed it in the user turn reads it as something to summarise.
        system += ("\n\nWhat you have learned of him:\n"
                   + "\n".join(f"- {line}" for line in frame))
    if persona:
        system += f"\n({persona})"
    blocks = []
    for kind, titles in grouped.items():
        blocks.append(f"### {kind}\n" + "\n".join(f"- {t}" for t in titles))
    user = (
        f"Headlines gathered for {target_date.isoformat()} "
        f"({sum(len(v) for v in grouped.values())} of them, "
        f"{len(kinds)} heading(s)):\n" + "\n\n".join(blocks)
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def group_by_topic(
        rows: Sequence[Mapping[str, Any]]) -> dict[str, list[str]]:
    """`{topic: [title, ...]}`, in a STABLE order, every row kept.

    The order is the topic's first appearance in `rows`, which is the fetch's
    source order, so the prompt's shape does not churn between two fires that
    saw the same feeds -- a prompt whose bytes move for no reason is a prefix
    that cannot be cached.

    `other` sorts LAST whatever its position, because it is the heading that
    means "nobody has classified this source yet" and it should not lead the
    briefing; it is still present, which is the half that matters (an
    unclassified source reaches the model rather than being dropped).

    **EVERY ROW IS KEPT AND THE COUNT IS THE CALLER'S TO CHECK.** This is the
    function the removed cap used to sit in front of, so it is exactly where a
    future "just trim it a bit" would go; there is no limit argument to pass.
    """
    out: dict[str, list[str]] = {}
    for row in rows:
        topic = str(row.get("topic") or "").strip() or topic_of(row)
        out.setdefault(topic, []).append(str(row.get("title") or ""))
    if TOPIC_OTHER in out:
        out[TOPIC_OTHER] = out.pop(TOPIC_OTHER)
    return out


def call_text(ctx: Any, messages: Sequence[Mapping[str, Any]],
              *, deadline_s: float = MODEL_TIMEOUT_S) -> tuple[str, str]:
    """One Tier A call at the pool's priority. Returns `(text, why)`.

    Never raises: a held call and a failed one are outcomes the faculty writes
    down, exactly as `mind/becoming.py`'s `call_json` does. The tier and the
    priority are forced by the pool (`mind/nightly.py`, `GatewayProxy`), so
    this faculty cannot promote itself out of 6.1's yield rule.

    BRIEF 562: a held call waits for the hold to lift and is asked again,
    through the one wait every nightly call takes (`becoming.through_holds`),
    bounded by the window's end; "held" is a hold the window outlasted.
    """
    from .becoming import through_holds

    gateway = getattr(ctx, "gateway", None)
    if gateway is None:
        return "", "no gateway"
    text, exc, held = through_holds(
        ctx, lambda: gateway.complete(list(messages), deadline_s=deadline_s,
                                      consumer="briefing"),
        wait_held=True, consumer="briefing")
    if held:
        return "", "held"
    if exc is not None:  # a failed call is an outcome
        why = f"{type(exc).__name__}: {exc}"
        log.info("briefing: the summary call did not complete (%s)", why)
        return "", why
    return truncate(text, SUMMARY_CHARS).strip(), ""


# -------------------------------------------------------------- the faculty


def nightly(store: StoreLike, digest: Any, target_date: _date, *,
            now: float | None = None, fresh_s: float | None = None) -> dict[str, Any]:
    """The `briefing` faculty. Tier A at priority 2, inside the window.

    Writes `state.mind.briefing` in every branch -- that is D10 -- and merges
    the digest's News row so s20's block carries the same words the Self block
    and the console will.
    """
    from .music import set_digest_row  # the shared digest-row merge; Part D's

    day = target_date.isoformat()
    at = float(now) if now is not None else _now()
    window = float(fresh_s) if fresh_s is not None else _fresh_of(digest)
    record = cache(store)
    rows = items(record)
    age = age_s(record, at)

    #: TASK 223: ONE read of his surfaces per summary, here, so the prompt
    #: and the row's provenance cannot disagree about what the model saw.
    frame, frame_provenance = interest_frame(store, now=at, target_date=target_date)
    status, text, why = _summarise(digest, record, rows, at, window, target_date,
                                   frame=frame)

    payload = {
        "date": day,
        "today": text,
        "status": status,
        "fetched_at": record.get("fetched_at"),
        "age_s": None if age is None else round(age, 1),
        "fresh_s": window,
        "items": len(rows),
        "sources": len(record.get("sources") or ()),
        "why": why,
        #: TASK 223: PROVENANCE ONLY -- which surfaces had content, how many
        #: lines, how many characters. The frame's LINES carry his subjects
        #: and never reach a row, a log or a results file.
        "frame": dict(frame_provenance),
    }
    if status == "summarised":
        payload["paragraphs"] = 1 + text.count("\n\n")
    #: BRIEF 415 (1): the row is the cache's headlines whether or not the
    #: model answered (an empty or held summary still has its items), and
    #: none when the cache is stale or empty -- "no news today" is the
    #: summary's line, not a headline. Stored on the briefing row as well, so
    #: the next nightly's re-run of this note (`becoming._news_lines`) reads
    #: the same headlines after the cache has been replaced.
    news = headlines(rows) if fresh(record, at, fresh_s=window) else []
    payload["headlines"] = news
    write_state(store, BRIEFING_STATE, payload, writer=WRITER)
    set_digest_row(store, "news", news, target_date, writer=WRITER)
    append_ledger(store, LEDGER_SOURCE, {
        "event": "briefing_summary", "date": day, "status": status,
        "items": len(rows), "age_s": payload["age_s"], "why": why,
        "headlines": len(news),
        "frame_lines": frame_provenance["lines"],
        "frame_chars": frame_provenance["chars"],
        "frame_surfaces": list(frame_provenance["surfaces"]),
        # s21: "records health `briefing_digest` false" on a model failure.
        HEALTH_KEY: status != "unavailable",
    }, writer=WRITER)
    log.info("briefing: %s for %s (%d item(s), age %s); news row %d headline(s)",
             status, day, len(rows), "unknown" if age is None else f"{age:.0f}s",
             len(news))
    return {
        "ok": status != "unavailable",
        "date": day,
        "status": status,
        "items": len(rows),
        "headlines": len(news),
        "age_s": payload["age_s"],
        "chars": len(text),
        "why": why,
        "frame": dict(frame_provenance),
        "gaps": dict(getattr(digest, "gaps", None) or {}),
    }


def _summarise(digest: Any, record: Mapping[str, Any], rows: list[dict[str, Any]],
               at: float, window: float, target_date: _date,
               *, frame: Sequence[str] = ()) -> tuple[str, str, str]:
    """`(status, text, why)`. The three branches of the table above.

    `frame` is task 223's interest block. It is passed in rather than built
    here so the ONE call that reads his surfaces happens at the caller, beside
    the row that records its provenance -- a second read here would be a
    second chance for the two to disagree about what was in the prompt.
    """
    if not fresh(record, at, fresh_s=window):
        age = age_s(record, at)
        why = (
            "no cache" if not record
            else "no items" if not rows
            else f"stale: {age:.0f}s > {window:.0f}s" if age is not None
            else "cache has no fetched_at"
        )
        return "no news", NO_NEWS, why
    text, why = call_text(digest, prompt(rows, target_date,
                                        persona=_persona(), frame=frame))
    if not text:
        return "unavailable", SENTINEL, why or "empty reply"
    return "summarised", text, ""


def headlines(rows: Sequence[Mapping[str, Any]], *, limit: int | None = None) -> list[str]:
    """BRIEF 415 (1): THE NEWS ROW IS THE FEED'S HEADLINES, never the summary.

    411 took the first sentence of each story under the model's `## Highlights`,
    and those are the briefing model's own sentences in the second person --
    11-07's note read "Because you enjoy gaming, you might be interested ...".
    The daily note is read back to him as memory and is never a model's prose,
    so the row is built from `items` (the cache, deduped) and never from the
    summary: up to `DIGEST_NEWS_LINES` headlines, each the item's own title as
    the cache holds it with its source named (`... (cbc.ca)`).

    WHICH THREE: the first headline of each KIND, in cache order (the fetch's
    source order), then the next ones in cache order if fewer kinds exist.
    The cache is source-ordered with five per feed, so "the first three" would
    be three of one feed's. The weather item is not a headline and is skipped
    (its `title` is a forecast). No items, no row.
    """
    from .becoming import DIGEST_NEWS_LINES
    from .daynotes import NOTE_ITEM_WORDS, clean_item

    count = DIGEST_NEWS_LINES if limit is None else int(limit)
    candidates = [r for r in rows
                  if TOPIC_WEATHER not in (str(r.get("topic") or ""), str(r.get("kind") or ""))
                  and str(r.get("title") or "").strip()]
    picked: list[int] = []
    kinds: set[str] = set()
    for i, row in enumerate(candidates):
        kind = str(row.get("topic") or TOPIC_OTHER)
        if kind not in kinds:
            kinds.add(kind)
            picked.append(i)
    picked += [i for i in range(len(candidates)) if i not in picked]
    chosen = [candidates[i] for i in sorted(picked[:count])]
    out = []
    for row in chosen:
        name = source_name(row.get("source"))
        title = clean_item(row.get("title"), max_words=NOTE_ITEM_WORDS - 1)
        out.append(f"{title} ({name})" if name else title)
    return out


def source_name(source: Any) -> str:
    """`https://www.cbc.ca` -> `cbc.ca`. The host, without `www.`; a weather or
    other scheme-only source is its own string."""
    raw = str(source or "").strip()
    try:
        host = (_urlsplit(raw).hostname or "").lower()
    except ValueError:
        host = ""
    host = host or raw
    return host[4:] if host.startswith("www.") else host


def _persona() -> str:
    """The persona note, when becoming can tell us one. "" otherwise."""
    try:
        from .becoming import persona_note

        return str(persona_note() or "")
    except Exception:  # noqa: BLE001 - the persona files are Ryan's open item
        return ""


#: The knob. Read from the environment because a faculty runs in a spawned
#: child of the brain's process and inherits its environment, which is the one
#: channel a knob has into the pool that does not widen `Faculty`.
FRESH_ENV = "BRAIN_BRIEFING_FRESH_S"


def _fresh_of(digest: Any) -> float:
    """The freshness window: the context's, then the environment's, then the
    module's derived default."""
    import os

    for value in (getattr(digest, "briefing_fresh_s", None), os.environ.get(FRESH_ENV)):
        try:
            if value:
                return float(value)
        except (TypeError, ValueError):
            continue
    return FRESH_S


def _now() -> float:
    import time

    return time.time()


#: The same argument `mind/music.py` records: `ledger.source` is
#: CHECK-constrained, migration 0008 is Part B's, and the briefing's rows are
#: the briefing integration's -- the fetch job already writes `integration`.
LEDGER_SOURCE = "integration"


def register_faculties() -> None:
    """`mind/faculties.py`: ORDER 94, Tier A at priority 2, after the digest.

    `deps=("daily_digest",)`: s1.1 runs briefing-summarize before the daily
    digest by the clock (21:01 against 23:30) so the digest's News row has that
    day's briefing, but Part B registers `daily_digest` at ORDER 5 and a
    faculty that merely sorted earlier would race it at pool size 2. Depending
    on it and merging the row afterwards makes the ordering a fact the pool
    enforces. A `daily_digest` that failed is a gap, not a skip (D1): the row
    is written anyway, on a block this faculty creates.
    """
    from .faculties import ORDER
    from .nightly import Faculty, register

    #: No rule gives this faculty a wall cap: briefing-summarize ran as its own
    #: job under s1's blanket 1800 s (scheduler.py:34,255-258), the window's
    #: ceiling here. s21's 60 s (briefing-summarize.py:40-41) is the digest
    #: call's deadline, carried as MODEL_TIMEOUT_S; FACULTY_TIMEOUT_S is that
    #: call plus the read and the two writes.
    register(
        Faculty(
            name="briefing",
            run=nightly,
            timeout_s=FACULTY_TIMEOUT_S,
            deps=("daily_digest",),
            tier="a",
            priority=2,
            order=ORDER["briefing"],
        )
    )


__all__ = [
    "BRIEFING_STATE",
    "CACHE_STATE",
    "FACULTY_TIMEOUT_S",
    "FRESH_ENV",
    "FRESH_S",
    "HEALTH_KEY",
    "HIGHLIGHTS",
    "ITEM_CHARS",
    "TOPIC_BY_HOST",
    "TOPIC_BY_SUBREDDIT",
    "TOPIC_OTHER",
    "TOPIC_WEATHER",
    "WEATHER_SCHEME",
    "feed_topic",
    "group_by_topic",
    "topic_of",
    "LEDGER_SOURCE",
    "MODEL_TIMEOUT_S",
    "NOT_CARRIED",
    "NO_NEWS",
    "SENTINEL",
    "FRAME_EMPTY_LINE",
    "FRAME_LINE_CHARS",
    "FRAME_MAX_LINES",
    "STORIES_MAX",
    "STORIES_MIN",
    "interest_frame",
    "RELATE_LINE",
    "SUMMARY_CHARS",
    "WRITER",
    "age_s",
    "cache",
    "call_text",
    "fresh",
    "headlines",
    "items",
    "nightly",
    "prompt",
    "register_faculties",
]
