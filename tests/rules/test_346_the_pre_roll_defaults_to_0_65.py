"""Decision 346 (Ryan: "let's set it to 0.65s"): the second listen's
pre-roll, `hearing.pre_roll_s`, defaults to 0.65 s in code, on the console's
spec and when the store has no row or fails; 0.5 stays the way back."""
from __future__ import annotations

from brain.console import knobs
from brain.gateway_voice import second_pass as sp


def test_the_code_default_is_0_65():
    assert sp.ONSET_PRE_ROLL_S == 0.65
    assert sp.PRE_ROLL_WAY_BACK_S == 0.5


def test_the_console_spec_and_a_storeless_read_default_to_0_65():
    spec = knobs.CATALOGUE_BY_NAME[sp.PRE_ROLL_KNOB]
    assert spec.value == 0.65
    assert sp.pre_roll_s(None) == 0.65
