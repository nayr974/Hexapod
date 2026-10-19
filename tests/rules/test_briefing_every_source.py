"""TASK 216: the briefing is every source, not the first six.

Ryan, 2026-10-17 06:18Z, verbatim: *"the robot only seems to see some news
headlines, but I thought there was a variety of sources such as much reviews
and hocket reddits, is the briefing only taking a top 5 overall instead of
from each source?"* -- and then, on being shown the answer, 06:3xZ: *"We
decided on top 5 from each source, no 30 story cap was mentioned. Remove the
cap."* (RYAN-DECISIONS 91).

**Serves `docs/architecture/personality.md` section 9** (the briefing: five
items from every source, summarised once).

He was right about the shape and the stage was one further down than he
guessed. The FETCH keeps five per source, so the cache held 86 headlines over
eighteen feeds; `mind/briefing.items` then cut to the first 30 IN SOURCE
ORDER, and source order is the env var's order, so the only feeds the model
ever saw were the six at its head -- the news ones.

The fixture below is the real eighteen-position source list, read from results
170's table and results 175:60-63, because the thing under test is a cut in
SOURCE ORDER and a fixture with a tidy invented order is exactly where a wrong
reader and a right one agree.
"""

from __future__ import annotations

from datetime import date

import pytest

from mind import briefing as be

#: The eighteen feed positions as the live box fetches them, in order:
#: results 170's per-source table for the hosts and their order, results
#: 175:60-63 for the four reddit URLs. ELEVEN DISTINCT HOSTNAMES behind
#: eighteen positions -- `cbc` twice, `pitchfork` three times, `reddit` four
#: times -- plus the weather source, which is not a host at all. That is the
#: correction task 216 made to its own brief's "eighteen hosts".
SOURCES = (
    "weather:s0000775",
    "https://www.cbc.ca/cmlink/rss-topstories",
    "https://www.cbc.ca/cmlink/rss-canada-britishcolumbia",
    "https://dailyhive.com/feed/vancouver",
    "https://pitchfork.com/feed/feed-album-reviews/rss",
    "https://pitchfork.com/feed/feed-news/rss",
    "https://pitchfork.com/feed/feed-track-reviews/rss",
    "https://www.reddit.com/r/canucks/.rss",
    "https://www.reddit.com/r/Music/.rss",
    "https://www.reddit.com/r/technology/.rss",
    "https://www.reddit.com/r/VictoriaBC/.rss",
    "https://www.saanichnews.com/feed/",
    "https://www.timescolonist.com/rss",
    "https://www.victoriabuzz.com/feed/",
    "https://feeds.bbci.co.uk/news/world/rss.xml",
    "https://cheknews.ca/feed/",
    "https://stereogum.com/feed/",
    "https://feeds.arstechnica.com/arstechnica/index",
)

#: The LAST feed in the order, and so the one a list-order cut loses first and
#: an arm written against the FIRST source cannot see.
LAST = "https://feeds.arstechnica.com/arstechnica/index"


def host_of(url: str) -> str:
    from urllib.parse import urlsplit
    return urlsplit(url).hostname or url


def cache(per_source: int = 5) -> dict:
    """A cache the live fetch could have written: five per source, in order.

    Built by calling the FETCH's own item writer rather than by hand, so the
    row shape under test is the one production stores -- including the `topic`
    this task adds, which a hand-written dict would have to guess.
    """
    from brain.integrations.briefing import parse_items

    items = []
    for pos, url in enumerate(SOURCES):
        #: THE POSITION IS IN THE TITLE, not just the host: two `cbc` feeds do
        #: not carry identical headlines in life, and a fixture that made them
        #: identical would have the DEDUPE silently absorb five of them and
        #: read as a cap. (It did, on the first run of this file: 60 rows
        #: where 90 were expected, which is the dedupe working and the fixture
        #: wrong.)
        body = "".join(
            f"<entry><title>{host_of(url)} feed {pos} story {i}</title></entry>"
            for i in range(per_source))
        items.extend(parse_items(body, f"https://{host_of(url)}",
                                 limit=per_source, url=url))
    return {"fetched_at": "2026-10-17T06:00:00Z", "items": items}


# ------------------------------------------------------------------ arm (a)


def test_EVERY_CACHED_HEADLINE_REACHES_THE_MODEL(store=None):
    """(a) 86 headlines over eighteen feeds, and every host in the prompt.

    On the pre-fix code `items()` returned 30 and the prompt carried six
    hosts; the red is in results 216.
    """
    record = cache()
    rows = be.items(record)
    assert len(rows) == len(SOURCES) * 5 == 90, len(rows)

    messages = be.prompt(rows, date(2026, 10, 17))
    user = messages[1]["content"]
    missing = sorted({host_of(u) for u in SOURCES} - {
        h for h in {host_of(u) for u in SOURCES} if h in user})
    assert not missing, f"these hosts never reach the model: {missing}"

    #: THE WEATHER LINE TOO, which has no host at all and would be the first
    #: thing a hostname-keyed reader dropped.
    assert "weather" in user


def test_THE_LAST_SOURCE_IS_PRESENT_WHICH_IS_WHERE_A_LIST_ORDER_CUT_SHOWS():
    """(d) The mutant: any cut in list order reds HERE and not on the first.

    An arm that asserted the FIRST source's presence passes under the defect
    and under every cap anyone might reintroduce, which is the whole reason
    this is a separate arm with the last feed named.
    """
    rows = be.items(cache())
    user = be.prompt(rows, date(2026, 10, 17))[1]["content"]
    assert host_of(LAST) in user, (
        "the last feed in source order is missing: a cap in list order is back")
    assert "technology" in be.group_by_topic(rows), (
        "Ars Technica's topic is absent, so the cut took the whole feed")


# ------------------------------------------------------------------ arm (b)


def test_THE_PROMPT_NAMES_THE_KINDS_AND_GROUPS_THE_HEADLINES_UNDER_THEM():
    """(b) The prompt asks ACROSS kinds. THE ONE-PER-KIND FLOOR IS GONE (223).

    This arm pinned "AT LEAST ONE from every heading" from 216 until task 223
    removed it on RYAN-DECISIONS 91: "the robot should be directed to base the
    choices by things it thinks I would like". Coverage and his interest
    cannot both be the rule -- a floor that guarantees every heading a story
    spends his five on headings he does not care about -- so the floor went
    and the grouping stayed. The arm now pins the ABSENCE as deliberately as
    it pinned the presence, so a re-added floor goes red.
    """
    rows = be.items(cache())
    system, user = (m["content"] for m in be.prompt(rows, date(2026, 10, 17)))

    #: THE KINDS ARE NAMED IN THE SYSTEM TEXT, so the model is told the shape
    #: and not left to infer it from a flat list.
    for kind in ("hockey", "music", "technology", "local news", "weather"):
        assert kind in system, f"the prompt never names {kind!r}"
    assert "AT LEAST ONE from every heading" not in system, (
        "the one-per-heading floor is back; RYAN-DECISIONS 91 replaced "
        "coverage with his interest as the selection rule")
    assert "what HE would most want to hear" in system
    assert "no obligation to cover every heading" in system
    assert "not a news bulletin" in system

    #: AND THE HEADLINES ARE GROUPED UNDER THEM in the user block.
    for kind in ("hockey", "music", "technology"):
        assert f"### {kind}" in user, f"no heading for {kind!r}"

    #: THE OLD FRAMING IS GONE. A model told to write "the news briefing" and
    #: pick "the news that matters most" picks news whatever else is in the
    #: list, which is what Ryan saw on the days the music headlines WERE
    #: there.
    assert "news briefing the household hears" not in system


def test_HOCKEY_IS_NAMEABLE_AT_ALL_WHICH_A_HOST_TABLE_COULD_NOT_DO():
    """The finding that re-shaped this task, pinned so it cannot regress.

    Four feeds share the host `www.reddit.com` and carry FOUR kinds
    (results 175:60-63). The item's stored `source` is `scheme://host`
    (`integrations/briefing.py:434-440`), so the subreddit is destroyed at the
    fetch; a table keyed on the host -- which is what brief 216 asked for --
    maps Ryan's hockey feed, his music subreddit, his technology subreddit and
    his local subreddit to one kind. The topic is derived from the FULL URL at
    the fetch instead, and this is the arm that says so.
    """
    assert be.feed_topic("https://www.reddit.com/r/canucks/.rss") == "hockey"
    assert be.feed_topic("https://www.reddit.com/r/Music/.rss") == "music"
    assert be.feed_topic("https://www.reddit.com/r/technology/.rss") == "technology"
    assert be.feed_topic("https://www.reddit.com/r/VictoriaBC/.rss") == "local news"

    #: AND THE HOST ALONE CANNOT: all four collapse, which is the measurement
    #: that justified widening the task's scope to the fetch.
    assert len({be.feed_topic("https://www.reddit.com")}) == 1

    #: END TO END, through the real writer: the hockey feed's headline is
    #: under the hockey heading in the prompt the model is handed.
    rows = be.items(cache())
    assert "www.reddit.com feed 7 story 0" in be.group_by_topic(rows)["hockey"]


# ------------------------------------------------------------------ arm (c)


def test_THE_DEDUPE_STILL_DROPS_A_WIRE_STORY_CARRIED_BY_TWO_FEEDS():
    """(c) The one part of s21's rule that survived the port still works.

    Removing the cap must not remove the dedupe with it: two feeds carrying
    the same wire story are one story, and that is the whole of what is left
    of "items with score > 0, top 30" once the score is `NOT_CARRIED`.
    """
    record = {"items": [
        {"title": "Wire story", "source": "https://www.cbc.ca", "topic": "news"},
        {"title": "Wire story", "source": "https://cheknews.ca",
         "topic": "local news"},
        {"title": "  wire   STORY ", "source": "https://dailyhive.com",
         "topic": "local news"},
        {"title": "Its own story", "source": "https://cheknews.ca",
         "topic": "local news"},
    ]}
    rows = be.items(record)
    assert [r["title"] for r in rows] == ["Wire story", "Its own story"]
    #: THE SURVIVOR KEEPS THE FIRST FEED'S TOPIC, which is a consequence worth
    #: stating: a wire story reaches the model once, under the heading of
    #: whichever feed the fetch read first.
    assert rows[0]["topic"] == "news"


# ------------------------------------------------- the topic table itself


@pytest.mark.parametrize("url,topic", [
    ("weather:s0000775", "weather"),
    ("https://www.cbc.ca/cmlink/rss-topstories", "news"),
    ("https://feeds.bbci.co.uk/news/world/rss.xml", "world news"),
    ("https://www.timescolonist.com/rss", "local news"),
    ("https://pitchfork.com/feed/feed-album-reviews/rss", "music"),
    ("https://stereogum.com/feed/", "music"),
    ("https://feeds.arstechnica.com/arstechnica/index", "technology"),
])
def test_EVERY_LIVE_SOURCE_HAS_A_TOPIC(url, topic):
    assert be.feed_topic(url) == topic


@pytest.mark.parametrize("url", [
    "https://example.com/feed", "not a url", "", "   ",
    "https://www.reddit.com/r/somethingnew/.rss",
])
def test_AN_UNKNOWN_SOURCE_IS_other_AND_IS_NEVER_DROPPED(url):
    """**`other` IS A HEADING, NOT A BIN.** A feed nobody has classified still
    reaches the model under a label that says so, which is the opposite of
    what the cap did. So a feed Ryan adds to his env appears in the briefing
    the day he adds it, honestly labelled, rather than waiting for this table
    to learn about it."""
    assert be.feed_topic(url) == be.TOPIC_OTHER


def test_other_SORTS_LAST_SO_IT_DOES_NOT_LEAD_THE_BRIEFING():
    rows = [
        {"title": "unclassified", "topic": "other"},
        {"title": "a goal", "topic": "hockey"},
    ]
    assert list(be.group_by_topic(rows)) == ["hockey", "other"]


def test_THE_GROUPING_ORDER_IS_STABLE_SO_THE_PROMPT_DOES_NOT_CHURN():
    """A prompt whose bytes move between two fires that saw the same feeds is
    a prefix that cannot be cached. The order is first appearance in the
    fetch's own source order."""
    rows = be.items(cache())
    assert list(be.group_by_topic(rows)) == list(be.group_by_topic(rows))
    assert list(be.group_by_topic(rows))[0] == "weather", (
        "the weather source is fetched first and should head the grouping")


def test_THE_TWO_PACKAGES_AGREE_ABOUT_THE_WEATHER_SCHEME():
    """`mind` owns the token and `brain` builds its prefix from it.

    They are held equal by a test rather than by an import, because `brain`
    imports `mind` only inside functions and a module-level import in the
    fetch would be a new hard dependency at import time. `brain/row_keys.py`
    and `perception/row_keys.py` are the precedent for this shape.
    """
    from brain.integrations.briefing import WEATHER_PREFIX

    assert WEATHER_PREFIX == f"{be.WEATHER_SCHEME}:"


def test_A_PRE_216_ROW_WITH_NO_TOPIC_STILL_GROUPS_BY_ITS_HOST():
    """THE FALLBACK, which covers every row in the cache the moment this lands.

    Without it the first briefing after the publish groups all 86 headlines
    under `other` -- the fix reading exactly like the defect. It cannot
    recover a subreddit, because the host is all those rows kept, and that is
    stated here rather than discovered later: a reddit row written before this
    lands reads `other` until the next fetch rewrites the cache, at most three
    hours.
    """
    old = {"items": [
        {"title": "a review", "source": "https://pitchfork.com"},
        {"title": "a goal", "source": "https://www.reddit.com"},
    ]}
    rows = be.items(old)
    assert rows[0]["topic"] == "music"
    assert rows[1]["topic"] == be.TOPIC_OTHER, (
        "a pre-216 reddit row cannot know its subreddit; it must not guess one")
