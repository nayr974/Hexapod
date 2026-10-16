"""TASK 211: every stamp a model reads is in the robot's one zone.

**THE OBSERVATION.** Ryan, 2026-10-16 23:0xZ: the inner life spent a pass
reasoning about a clock gap — its `## Now` line read 3:49 PM PDT while the
recalled events beside it read about 10 PM. The same instants, seven hours
apart, in one prompt. The model did what any reader would and treated the gap
as a fact about the world.

**THE ARMS ARE RED-FIRST** against the pre-211 renderer, which was
`str(ts).replace("T", " ")[:16]` under a comment reading *"minute
granularity, like `## Now`"* — like it in granularity, unlike it in ZONE,
which is the dimension the reader used it in.

**NOTHING HERE TOUCHES A LIVE SURFACE.** Fixture text only: no live hit, no
snippet, no label, and none of the robot's reflection text. The one string
rendered is this file's own invention.
"""

from __future__ import annotations

import ast
import datetime as dt
import pathlib
from zoneinfo import ZoneInfo

from brain.context.blocks import render_now
from brain.context.recall import Hit, render_recall_block
from brain.context.stamps import render_stamp

REPO = pathlib.Path(__file__).resolve().parents[2]
VAN = ZoneInfo("America/Vancouver")

#: THE DISCRIMINATING INSTANT, and choosing it is half the test: 05:30 UTC on
#: the 17th is 22:30 on the SIXTEENTH in Vancouver, so **the UTC and local
#: DAYS differ**, not merely the hour. A fixture at midday would have the same
#: date on both sides and would pass against the unfixed renderer for seven
#: hours of every day — the where-a-wrong-reader-and-a-right-one-agree fault.
UTC_STAMP = "2026-10-17T05:30:00.000Z"
LOCAL_DAY = "2026-10-16"
LOCAL_HHMM = "22:30"


def a_hit(ts: str = UTC_STAMP) -> Hit:
    """A recall hit with invented text. Never a live row."""
    return Hit(source_table="turns", source_id=1,
               text="the kettle keeps tripping the breaker",
               score=1.0, legs=(), ts=ts)


def recall_line(tz: dt.tzinfo | None) -> str:
    block = render_recall_block([a_hit()], tz=tz)
    lines = [ln for ln in block.splitlines() if ln.startswith("- ")]
    assert lines, f"the block rendered no recall line: {block!r}"
    return lines[0]


def test_a_recalled_stamp_is_the_robots_local_day_and_hour():
    """ARM 1: the local hour on a known UTC stamp whose days differ.

    Red before 211: the line read `2026-10-17 05:30`, the stored UTC, which is
    the next DAY and seven hours out.
    """
    line = recall_line(VAN)
    assert f"{LOCAL_DAY} {LOCAL_HHMM}" in line, line
    assert "2026-10-17" not in line, (
        "the recalled stamp is still the stored UTC day: the robot's clock "
        "says the 16th and the line says the 17th")


def test_recall_and_the_now_line_agree_to_the_minute():
    """ARM 2: the two renderers, on the same instant, in one prompt.

    This is the arm that is actually about Ryan's observation. Arm 1 could be
    satisfied by a recall renderer that converted to SOME zone; this one
    requires it to be the zone `## Now` uses, which is the only thing that
    stops a model reading a gap.
    """
    at = dt.datetime.fromisoformat(UTC_STAMP.replace("Z", "+00:00"))
    now_line = render_now(at.timestamp(), "America/Vancouver")
    line = recall_line(VAN)

    # `## Now` writes `... · 10:30 PM PDT`; recall writes `22:30`. Compare the
    # INSTANT both claim, not the spelling: a string compare would pass on two
    # renderers that agreed about nothing but their format.
    assert LOCAL_HHMM in line, line
    assert "10:30 PM" in now_line, now_line
    assert str(at.astimezone(VAN).day) in now_line

    #: AND THE PAIR IS ASSERTED AS A PAIR. Rendering both from one instant and
    #: checking they name the same wall-clock minute is the property; either
    #: alone is a format test.
    assert render_stamp(UTC_STAMP, VAN) == f"{LOCAL_DAY} {LOCAL_HHMM}"


def test_no_prompt_renderer_builds_a_stamp_by_slicing_an_iso_string():
    """ARM 3: AN AST PIN ON THE ZONELESS SHAPES, so the fix cannot be undone
    by someone reaching for the obvious thing again.

    The pre-211 shape was `str(ts).replace("T", " ")` followed by a slice —
    no zone anywhere, and it read as reasonable. Both halves are pinned,
    because either alone is a shape somebody will write: the `T`-swap says
    "I am formatting a stored stamp" and the slice says "to the minute".

    Found by AST over the context package rather than by grep, so a comment
    or a docstring mentioning `replace("T", " ")` does not count — a grep
    denominator that matches the prose explaining a rule is this project's
    own recorded fault.
    """
    offenders: list[str] = []
    for path in sorted((REPO / "brain" / "src" / "brain" / "context").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if not (isinstance(func, ast.Attribute) and func.attr == "replace"):
                continue
            args = node.args
            if len(args) != 2:
                continue
            if all(isinstance(a, ast.Constant) for a in args) and \
                    args[0].value == "T" and args[1].value == " ":
                offenders.append(f"{path.name}:{node.lineno}")

    assert offenders == [], (
        "a prompt renderer is building a stamp by swapping the ISO `T` for a "
        f"space, which carries no zone: {offenders}. Use "
        "`context.stamps.render_stamp`, which takes the robot's tzinfo.")


def test_the_renderer_fails_soft_and_reads_a_naive_stamp_as_utc():
    """The store writes `...Z` everywhere, so a stamp with no zone marker is
    UTC; reading it as local would be the same class of error this module
    removes. And an unparseable stamp costs a date, never a turn."""
    assert render_stamp("2026-10-17 05:30:00", VAN) == f"{LOCAL_DAY} {LOCAL_HHMM}"
    assert render_stamp(None, VAN) == ""
    assert render_stamp("", VAN) == ""
    assert render_stamp("not a stamp", VAN) == ""
    # An epoch is accepted too, because `Hit.ts` is text and other callers
    # hold floats; both must land on the same minute.
    at = dt.datetime.fromisoformat(UTC_STAMP.replace("Z", "+00:00"))
    assert render_stamp(at.timestamp(), VAN) == f"{LOCAL_DAY} {LOCAL_HHMM}"


def test_no_zone_renders_utc_and_not_the_boxs_zone():
    """**THE CHOICE THAT KEEPS THIS BOX FROM HIDING THE BUG.** `tz=None`
    renders UTC, never `.astimezone()`.

    gx10-2's own zone is `America/Vancouver`, the same as the robot's, so a
    renderer defaulting to the BOX would have looked correct here and been
    wrong on any box whose zone differs — and `store.boundary.service_day`
    does exactly that today (results 211's census; it is right on this box by
    coincidence, not by construction).
    """
    assert render_stamp(UTC_STAMP, None) == "2026-10-17 05:30"
