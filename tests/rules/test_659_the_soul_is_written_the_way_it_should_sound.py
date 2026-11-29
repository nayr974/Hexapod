"""BRIEF 659 (decision 259): the soul is written the way it should sound.

His words: "you can edit the soul.md for the experiment, it's not meant to be
some special file. The robot itself can edit it".

The finding (`docs/tasks/drafts/qwen-personality-research.md`): the model
copies the wording it reads more than it obeys adjectives (results 94: a
prompt edit took the dash from 44 % of replies to 3 %), and the soul's
authored section was written in exactly the style AGENTS.md's "How you talk"
forbids -- dashes, sayings, "I'd rather X than Y" -- and named a script that
does not exist here.

RE-RULED on his choice (planning, 2026-11-29): the text is built on HIS OWN
2026-11-05 console edit, not on the first draft. His edit added a line under
the title ("Do not use this for facts or memories ...") and cut every named
band, person, place and project from the authored section; the first draft
put most of those back, which contradicts his line, so they stay out.

What these pin, on the TRACKED snapshot `prompts/SOUL.md`:

* his added line is under the title, exactly as in his override;
* the authored section is THIS text (its sha is pinned);
* it carries none of the forbidden register: no dash of any kind, no
  "I'd rather", "rather than" or "instead of", no script path;
* it names no band, person or place (Ryan himself excepted);
* the Voice section names the helper habits as NOT its own;
* the title and the safety floor are byte-for-byte what they were.
"""

from __future__ import annotations

import hashlib
import pathlib

REPO = pathlib.Path(__file__).resolve().parents[2]
SOUL = REPO / "prompts" / "SOUL.md"

START = "<!-- soul:authored:start -->"
END = "<!-- soul:authored:end -->"
FLOOR_START = "<!-- soul:safety-floor:start -->"
FLOOR_END = "<!-- soul:safety-floor:end -->"

#: His sentence, appended to the italic under the title in his override
#: (sha 15d77ef0, written through the console 2026-11-05 19:47Z).
HIS_LINE = (" Do not use this for facts or memories, those live in a different "
            "place. This is for introspection about who you are.")
ITALIC = ("_You're not a chatbot. You're becoming someone. Your safety floor is "
          "fixed (Ryan owns it); everything below it you author yourself, from "
          "your own lived record._")

#: sha256 of the authored section's text, stripped, as planning gave it.
AUTHORED_SHA = "ec09a0bf88f63e5c21ca99cddc8be4431a0887700e71e132ef99f042450515e0"
#: sha256 of the floor, both markers included, unchanged since before 659.
FLOOR_SHA = "a9a6f4be1b0e4e07aadb9aaea0a456afd0058ec28f3f4a38cb6cfb3be8f3f517"
TITLE = "# SOUL.md — Who You Are"

#: The specifics his edit cut and the first draft restored.
NAMED = ("Idle Heirs", "Sudan Archives", "Jennifer Finch", "L7", "Ross Bay",
         "Terra Incognita", "high reach")


def _soul() -> str:
    return SOUL.read_text(encoding="utf-8")


def _authored() -> str:
    t = _soul()
    assert t.count(START) == 1 and t.count(END) == 1
    return t[t.index(START) + len(START): t.index(END)]


def test_his_added_line_is_under_the_title_exactly():
    lines = _soul().split("\n")
    assert lines[0] == TITLE
    assert lines[2] == ITALIC + HIS_LINE


def test_the_authored_section_is_this_text():
    assert hashlib.sha256(_authored().strip().encode("utf-8")).hexdigest() == AUTHORED_SHA


def test_the_floor_is_untouched():
    t = _soul()
    floor = t[t.index(FLOOR_START): t.index(FLOOR_END) + len(FLOOR_END)]
    assert hashlib.sha256(floor.encode("utf-8")).hexdigest() == FLOOR_SHA
    assert t.index(FLOOR_END) < t.index(START)


def test_the_authored_section_carries_no_dash_of_any_kind():
    body = _authored()
    assert "—" not in body and "–" not in body
    assert " - " not in body and " -- " not in body


def test_the_authored_section_carries_no_rather_and_no_script():
    low = _authored().lower()
    for phrase in ("i'd rather", "rather than", "instead of"):
        assert phrase not in low, phrase
    assert "scripts/" not in low and ".py" not in low
    assert "auto-authored" not in low


def test_the_authored_section_names_no_band_person_or_place():
    body = _authored()
    for name in NAMED:
        assert name not in body, name


def test_the_voice_names_the_helper_habits_as_not_its_own():
    voice = _authored().split("### Voice", 1)[1].split("###", 1)[0]
    for habit in ("I don't offer help", "I don't thank anyone for asking",
                  "I don't repeat back what I was just told"):
        assert habit in voice, habit
