"""BRIEF 733b (bands): "when" is said in coarse bands, so a speculation and its
commit read the same words except at a band edge.

Planning's ruling on 1571adf00: the own-line block said "I said it 2 hours 19
minutes ago.", a text that moves every minute, so a speculation built at his
pause and the commit after it differed across a minute boundary and the
speculation was not adopted. The speculation invariant matters more than the
minute. The bands, one table (`stamps.when_words`), used by the own-line block
and by `recall.dated` for a time within the day; a row from another day keeps
its date.

Every arm was seen to fail on 1571adf00.
"""

from __future__ import annotations

import datetime as dt

import pytest
from brain.context import recall as recall_mod
from brain.context import stamps
from brain.social import own_line

#: 23:00 UTC, late in its day, so every band before "yesterday" stays inside
#: the day and the rows a day or two back fall on the days named.
NOW = dt.datetime(2026, 12, 2, 23, 0, tzinfo=dt.UTC).timestamp()
M = 60.0
H = 3600.0


@pytest.mark.parametrize("ago,words", [
    (0, "just now"), (119, "just now"),
    (120, "a few minutes ago"), (10 * M, "a few minutes ago"),
    (10 * M + 1, "about 10 minutes ago"), (14 * M, "about 10 minutes ago"),
    (15 * M, "about 20 minutes ago"), (44 * M, "about 40 minutes ago"),
    (45 * M, "about 50 minutes ago"), (50 * M, "about 50 minutes ago"),
    (50 * M + 1, "about an hour ago"), (89 * M, "about an hour ago"),
    (90 * M, "about 2 hours ago"), (2 * H + 19 * M, "about 2 hours ago"),
    (5 * H + 29 * M, "about 5 hours ago"),
    (5 * H + 30 * M, "earlier today"), (22 * H, "earlier today"),
    (23 * H + 1, "yesterday"), (46 * H, "yesterday"),
    (48 * H, "on 2026-11-30"),
])
def test_the_band_table_and_its_edges(ago, words):
    assert stamps.when_words(NOW - ago, NOW) == words


def test_the_speculation_and_the_commit_read_one_text_inside_a_band():
    """Two reads 50 s apart (the pause, then the commit) give the same
    own-line block. RED on 1571adf00: "2 hours 19 minutes" then "2 hours 20"."""
    at = NOW - (2 * H + 19 * M + 30)
    row = {"said": "I think it was \"oranges\". Does that ring a bell?", "at": at}
    pause = own_line.render(row, now=NOW)
    commit = own_line.render(row, now=NOW + 50)
    assert pause == commit
    assert "about 2 hours ago" in pause


def test_a_recalled_time_within_the_day_is_banded_and_another_day_keeps_its_date():
    at_today = dt.datetime.fromtimestamp(NOW - 22 * M, dt.UTC).isoformat()
    out = recall_mod.dated("You had a bowl there a minute ago, what was in it?",
                           at_today, now=NOW)
    assert "about 20 minutes ago" in out and "a minute ago" not in out, out
    at_before = dt.datetime.fromtimestamp(NOW - 30 * H, dt.UTC).isoformat()
    out = recall_mod.dated("You had a bowl there a minute ago, what was in it?",
                           at_before, now=NOW)
    assert "on 2026-12-01" in out and "a minute ago" not in out, out
