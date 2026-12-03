"""767 (8): "when I said it" is banded in his zone, not in UTC days. A line
said at 15:00 his time and read at 22:00 the same evening is "earlier today";
in UTC days it read "yesterday". Seen RED before the fix.
"""

from __future__ import annotations

import datetime as dt
import time
from zoneinfo import ZoneInfo

from brain.social import own_line, thread_note
from mind.common import DEFAULT_TZ

ZONE = ZoneInfo(DEFAULT_TZ)


def _evening() -> tuple[float, float]:
    """15:00 and 22:00 his time, two days back from the clock (no literal)."""
    day = (dt.datetime.fromtimestamp(time.time(), ZONE) - dt.timedelta(days=2)).date()
    said = dt.datetime.combine(day, dt.time(15, 0), ZONE).timestamp()
    read = dt.datetime.combine(day, dt.time(22, 0), ZONE).timestamp()
    return said, read


def test_the_own_line_says_earlier_today_in_his_zone():
    said, read = _evening()
    text = own_line.render({"said": "Did you find the charger?", "at": said}, now=read)
    assert "I said it earlier today." in text, text


def test_the_follower_note_says_earlier_today_in_his_zone():
    said, read = _evening()
    note = {"on": "the charger", "open": [{"kind": "asked", "cite": 1, "at": said,
                                           "what": "Did you find the charger?"}]}
    text = thread_note.render(note, now=read)
    assert "earlier today" in text, text
