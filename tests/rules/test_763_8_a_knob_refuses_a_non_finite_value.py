"""763 (8): a knob write refuses NaN, inf and -inf.

Planning's code review: `brain/console/knobs.py`'s bounds check compares the
coerced value with `min` and `max`, and NaN compares false with both, so it
passed; inf passed a knob with no `max`. Seen RED before the fix.
"""

from __future__ import annotations

import pytest
from brain.console import knobs
from brain.console.errors import ConsoleError

ROW = {"type": "float", "min": 0.0, "max": 4.0, "choices": None}
OPEN = {"type": "float", "min": None, "max": None, "choices": None}


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf"),
                                   "nan", "inf", "-Infinity"])
@pytest.mark.parametrize("row", [ROW, OPEN])
def test_a_non_finite_value_is_refused_as_422(row, value):
    with pytest.raises(ConsoleError) as got:
        knobs.validate("robot.beep_volume", dict(row), value)
    assert got.value.status == 422


def test_a_finite_value_still_passes():
    assert knobs.validate("robot.beep_volume", dict(ROW), 1.5) == 1.5
