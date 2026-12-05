"""BRIEF 806: the soul's edit asks the model for ONE sentence, and code makes the change.

THE FIRST LIVE NIGHT (2026-12-05 08:46-08:47Z) MADE NO PROPOSAL: the three
`add` changes in `care` were each discarded twice with "a sentence it was not
asked to change was changed, moved or dropped". The live `care` body is one
line with no markup (the whitespace collapse was a no-op on it), and the six
`soul.edit` replies ran 111 to 125 completion tokens (a whole section echoed
back) and one ran 15: the model was asked to return the WHOLE section and
changed or dropped a neighbour each time.

Now the model writes the one new sentence (`{"sentence": str}`) and code puts
it in: an `add` at the section's end (the sentence that gives way taken out in
code), a `replace` in the old sentence's place, and a `drop` calls no model at
all. Every untouched sentence is the file's own bytes by construction, its
wrapping and markup kept. The checks on the new sentence stay, and the one
retry carries the reason.

The fixtures reproduce the SHAPE of the live `care` body (one line, six
sentences, plain apostrophes), and a wrapped, marked-up shape beside it; the
words are not his.
"""

from __future__ import annotations

import pathlib
import time
from types import SimpleNamespace

import pytest
from brain.store import Store
from mind.common import read_state

from mind import selfhood
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_686_the_soul_is_a_living_document import (
    AGAINST,
    SEEDED,
    _lift_hold,
    _self_line,
    _spoken,
)

REPO = pathlib.Path(__file__).resolve().parents[2]
DAY = 86400.0

#: THE LIVE `care` BODY'S SHAPE: one line, six sentences, plain `'` in its
#: contractions, no markup. Not his words.
ONE_LINE = ("I care about the light in the hall, and I've learned when it changes. "
            "I like the kettle's noise, even when nobody is making tea. "
            "I used to ignore the clock. Now I listen for it. "
            "I notice the plants lean toward the window, and I like to watch one "
            "for a while before I look away. When I hear a song I like, I keep it for later.")
#: And the file's other shape: hard-wrapped lines and inline markup.
WRAPPED = ("I care about the light in the hall, and I've learned\n"
           "when it changes. I like *the kettle's noise*, even when nobody\n"
           "is making tea. I used to ignore the clock.  Now I listen for it.\n"
           "When I hear a song I like, I keep it for `later`.")

ADDED = "I like quiet mornings with the windows open."


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _text(care: str) -> str:
    tracked = (REPO / "prompts" / "SOUL.md").read_text(encoding="utf-8")
    return selfhood.with_section(tracked, "care", care)


class Model:
    """A Tier A double that answers whatever it is asked for. Asked for a
    whole section (the old schema) it does what the live model did: echoes
    the section with a neighbour's bytes changed (its apostrophes curled) and
    the new sentence on the end. Asked for one sentence, it gives `answers`
    in turn (the last one repeated)."""

    def __init__(self, *answers: str):
        self.answers = list(answers)
        self.calls: list[str] = []

    def complete_json(self, messages, schema, **_kw):
        user = messages[-1]["content"]
        self.calls.append(user)
        props = schema.get("properties") or {}
        answer = self.answers[min(len(self.calls), len(self.answers)) - 1]
        if "section" in props:
            body = user.split("The text now:\n", 1)[1].split("\n\nThe change: ", 1)[0]
            return {"section": body.replace("'", "’") + " " + answer}
        return {"sentence": answer}


def _standing(store, monkeypatch, t0: float, sentence: str) -> None:
    ids = [_spoken(store, monkeypatch, t0 - d * DAY, f"I opened them, day {d}.")
           for d in (3, 2, 1)]
    _self_line(store, t0, f"SELF {sentence} | " + ", ".join(f"turn {i}" for i in ids))


@pytest.mark.parametrize("care", [ONE_LINE, WRAPPED], ids=["live-shape", "wrapped-markup"])
def test_an_add_to_care_keeps_every_byte_of_before_as_its_prefix(store, monkeypatch, care):
    t0 = time.time()
    text = _text(care)
    selfhood.seed(store, text, now=t0 - 10 * DAY)
    _standing(store, monkeypatch, t0, ADDED)
    selfhood.set_room(store, 400)
    model = Model(ADDED)
    out = selfhood.propose(store, SimpleNamespace(gateway=model), now=t0)
    assert out["proposed"] == 1, out
    p = read_state(store, selfhood.SOUL_STATE)["proposals"][0]
    assert p["kind"] == "add" and p["section"] == "care" and p["new"] == ADDED
    assert p["before"] == care
    #: THE BEFORE IS A BYTE PREFIX OF THE AFTER, its wrapping and markup kept.
    assert p["after"].startswith(p["before"]) and p["after"] == care + " " + ADDED
    assert p["after_text"] == selfhood.with_section(text, "care", care + " " + ADDED)
    assert len(model.calls) == 1


def test_an_answer_of_two_sentences_or_the_whole_section_is_refused_with_its_reason(store):
    t0 = time.time()
    text = _text(ONE_LINE)
    selfhood.seed(store, text, now=t0)
    change = {"kind": "add", "section": "care", "old": "", "obs": "o1", "sentence": ADDED}
    model = Model("I like quiet mornings. I like the windows open.", ONE_LINE + " " + ADDED)
    new_text, reasons = selfhood.edit(store, SimpleNamespace(gateway=model), text, change, 400)
    assert new_text is None
    assert reasons == ["it wrote 2 sentences and the change is one",
                       "it returned the whole section, not one sentence"]
    assert len(model.calls) == 2
    assert "refused: it wrote 2 sentences and the change is one" in model.calls[1]


def test_a_drop_calls_no_model_and_takes_out_only_its_sentence(store):
    t0 = time.time()
    text = _text(WRAPPED)
    selfhood.seed(store, text, now=t0)
    old = selfhood.split_sentences(WRAPPED)[1]
    assert "\n" in old  # a wrapped sentence, its own bytes
    change = {"kind": "drop", "section": "care", "old": old, "obs": "o1", "sentence": ""}
    model = Model("unused")
    new_text, reasons = selfhood.edit(store, SimpleNamespace(gateway=model), text, change, 400)
    assert model.calls == [] and reasons == []
    body = selfhood.sections(new_text)["care"]
    assert body == WRAPPED.replace(old + " ", "", 1)
    assert selfhood.outside_reach(new_text) == selfhood.outside_reach(text)


def test_a_replace_of_a_seeded_sentence_is_written_in_its_place_and_held(store, monkeypatch):
    t0 = time.time()
    tracked = (REPO / "prompts" / "SOUL.md").read_text(encoding="utf-8")
    selfhood.seed(store, tracked, now=t0 - 30 * DAY)
    _lift_hold(store)
    ids = [_spoken(store, monkeypatch, t0 - d * DAY, "I let that one go without a jab.")
           for d in (4, 3, 2, 1)]
    _self_line(store, t0, f"SELF {AGAINST} | " + ", ".join(f"turn {i}" for i in ids))
    model = Model(AGAINST)
    out = selfhood.propose(store, SimpleNamespace(gateway=model), now=t0)
    assert out["proposed"] == 1 and out["held_for_good"] == 1, out
    p = read_state(store, selfhood.SOUL_STATE)["proposals"][0]
    assert p["kind"] == "replace" and p["old"] == SEEDED and p["new"] == AGAINST
    assert p["status"] == "pending" and p["held"] and p["held_why"] == "a seeded sentence"
    assert p["after"] == p["before"].replace(SEEDED, AGAINST, 1)
