"""TASK 77 PART C: a bootstrap prompt may not name a household fixture in an
example.

The fault, 2026-09-06 to 2026-09-23. `prompts/TOOLS.md` used

    "Is the kitchen light on?" is a question about the room model and about
    the lights, not a reason to look.

as the example of a question that is *not* a reason to call `camera`. `TOOLS`
is one of the static bootstrap files (`brain/context/bootstrap.py:ORDER`), so
that sentence was in the head of the stable prefix of **every** prompt the
robot has ever been given. The model did not read it as a made-up example. It
read it as a fixture in its house: the first time the kitchen light came up it
answered as a direct observation, a bench session then filed a
`note_curiosity` about how to sense it (`partE-baseline`,
2026-09-06T21:27:40Z), the curiosity became a durable `state` row that
`mind.residents` has maintained since, and seventeen days later Ryan is still
being told about a kitchen light his robot has never seen.

**The rule.** An example inside quotation marks in a bootstrap file is text the
model is shown as a thing that was said in its own house, so it may not name a
household fixture. Anything that must -- a counter-example whose whole point is
that the robot CANNOT sense the thing -- is listed in `ALLOWED` with the reason
it is allowed. The list is the mechanism: the next example cannot seed the
house without someone writing down why it is safe.

The scan is deliberately narrow. It reads only double-quoted spans, so
ordinary prose about lights, doors and windows -- of which these files have
plenty, including the paragraph that tells the robot it has no light sense --
is untouched, and only a sentence dressed as something somebody said is
checked.
"""

from __future__ import annotations

import pathlib
import re

import pytest

PROMPTS = pathlib.Path(__file__).resolve().parents[2] / "prompts"

#: Fixtures and fittings of a house. A quoted example naming one of these is
#: read by the model as a thing that exists where it lives.
HOUSEHOLD = re.compile(
    r"\b(?:kitchen|lights?|lamps?|doors?|doorbell|deliver(?:y|ies)|windows?"
    r"|kettle|fridge|freezer|thermostat|oven|stove|dishwasher|microwave"
    r"|couch|sofa|blinds|curtains?|hallway|garage|bathroom|bedroom|porch"
    r"|mailbox|parcel|driveway|furnace|radiator)\b",
    re.IGNORECASE,
)

#: Every quoted example that is allowed to name one, with the reason. Matched
#: on the text INSIDE the quotes, exactly.
ALLOWED: dict[str, str] = {
    # Task 77 Part C's replacement for the kitchen light. A lighthouse is not
    # in anybody's house, so an example built on it cannot be mistaken for a
    # fixture the robot lives with.
    "Is the lighthouse lamp on?":
        "a lighthouse is not a household fixture; this is the replacement for "
        "the kitchen light",
    # `prompts/AGENTS.md`, the reminder section. These two are the passage that
    # DENIES the sense -- the bullet they sit in opens "You have no light /
    # temperature / door sense" and the second quote is the robot saying so out
    # loud. A denial cannot seed a fixture; it removes one.
    "when the man leaves, check the lights":
        "the ungroundable request the next bullet refuses",
    "check if the lights are off":
        "the ungroundable request, quoted so it can be refused",
    "I can't sense the lights, but when he leaves I can look — or check the "
    "smart ones, if I have that today. Which?":
        "the robot saying it cannot sense them",
    # `prompts/appraiser.md`. Figurative: an open door is a readiness to talk,
    # not a door.
    "that rare held gaze — a soft open door": "figurative, not a fixture",
    "an open door": "figurative, not a fixture",
}

_QUOTED = re.compile(r'"([^"\n]{3,400})"')


def _examples() -> list[tuple[pathlib.Path, int, str]]:
    out: list[tuple[pathlib.Path, int, str]] = []
    for path in sorted(PROMPTS.glob("*.md")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for match in _QUOTED.finditer(line):
                out.append((path, number, match.group(1)))
    return out


def test_the_prompts_directory_is_where_it_is_expected():
    """A scan that finds nothing must be shown it can find something."""
    assert PROMPTS.is_dir()
    found = _examples()
    assert len(found) > 50, f"only {len(found)} quoted examples -- the scan is not reading"
    assert any("lighthouse lamp" in text for _, _, text in found)


def test_no_bootstrap_example_names_a_household_fixture():
    """The rule. A new example that names one fails here until it is either
    rewritten or added to `ALLOWED` with its reason."""
    offenders = [
        f"{path.name}:{number}: \"{text}\""
        for path, number, text in _examples()
        if HOUSEHOLD.search(text) and text not in ALLOWED
    ]
    assert not offenders, (
        "a quoted example in a bootstrap prompt names a household fixture; the "
        "model reads these as things in its own house (task 77 Part C, the "
        "kitchen light):\n  " + "\n  ".join(offenders)
    )


def test_the_kitchen_light_is_gone_from_the_prompts():
    """The specific one, by name, because it is the one that cost seventeen
    days: `prompts/TOOLS.md` shipped "Is the kitchen light on?" as the camera
    routing example from 2026-09-06."""
    for path in sorted(PROMPTS.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        assert "kitchen light" not in text.lower(), path.name


@pytest.mark.parametrize("quoted", sorted(ALLOWED))
def test_every_allowance_is_still_in_a_prompt(quoted: str):
    """An allowance for an example nobody uses any more is a hole left open."""
    assert any(text == quoted for _, _, text in _examples()), (
        f"{quoted!r} is allowed but no prompt says it any more -- drop the "
        f"allowance rather than leave the noun permitted"
    )
