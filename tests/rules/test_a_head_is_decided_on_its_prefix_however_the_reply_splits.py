"""A head is decided on its prefix, however the reply splits (planning's PREFIX ruling).

THE PROPERTY. The filter's voice is a function of the reply's TEXT, never of
how the stream cut it: every recorded text below, fed at chunk sizes 1, 3, 7
and whole, voices the SAME text at all four. Every head rule decides at its
DECISION POINT -- the first character at which the head stops holding, which
is where a live stream of one-character deltas decides -- and reads the head
to that point only. Two holes this closes, each a rule that read further when
the text arrived whole than when it arrived split:

* the leading tag (4d364acd5): a tag split at its "[" was released before any
  head rule read it (13110, 9454, 8400, 3324);
* 670's tool identifier: a whole reply was searched to its end, so an answer
  to his own question about its tools ("I have `recall_memory`", 3498, 19661,
  19667, 19728) was dropped whole and spoken split. It is spoken at every
  size, as the live stream did; an identifier AT the head ("I should call
  enrol_face ...", 7705) is caught at every size.

No hold is lengthened: a stream of one-character deltas decides exactly where
it did (bench/prefix/first_audio.txt).

THE RULES, enumerated (`RULES`): each has recorded exemplars and the effect
it has on them at every size, so a rule is proved to be exercised by the
fixtures the property runs on. A new planning pattern or a new form fails
`test_every_head_rule_is_enumerated` until it is listed here with an
exemplar; a new rule that depends on the split fails the property.

Fixtures: `tests/rules/fixtures/head_rules_split.json`, built by
`bench/prefix/build_fixture.py` from gx10-1 `turns` read-only (every text
voiced since 670, every voiced tagged-head row since 2026-09-01, the rule
exemplars by id), brief 701's none-arm requests, and the rule tests' own texts
where the store has none (515's `<think>` forms; the store has zero).
"""

from __future__ import annotations

import json
from pathlib import Path

import brain.turn.think_filter as tf
import pytest
from brain.turn.think_filter import ThinkFilter

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "head_rules_split.json")
                      .read_text())
BY_ID = {r["id"]: r for r in FIXTURES}
SIZES = (1, 3, 7, None)

#: (rule, where in think_filter.py, exemplar fixture ids, effect at every size):
#: "spoken" byte-identical, "silent" nothing voiced, "cut" part of it voiced.
RULES: list[tuple[str, str, list[str], str]] = [
    ("515 <think> span dropped", "_scan FORM_TAG_PAIR",
     ["515 tag pair", "515 tag pair mid-reply"], "cut"),
    ("515 <think> never closed", "_scan FORM_UNCLOSED", ["515 unclosed"], "silent"),
    ("515 lone </think> after a held head: the head is thinking", "_scan FORM_CLOSE_ONLY",
     ["515 close tag after a held head"], "cut"),
    ("515 lone </think> after a released head: the tag alone goes", "_scan FORM_CLOSE_ONLY",
     ["515 close tag after a released head", "515 close tag after a digit",
      "515 close tag after a held-then-released head"], "cut"),
    ("515 Thinking:/Reasoning: prefix", "_REASONING_HEAD[0]", ["9537"], "silent"),
    ("515 okay/so + listener", "_REASONING_HEAD[1]", ["8134"], "silent"),
    ("515 listener + speech verb", "_REASONING_HEAD[2]",
     ["none 15 request 0", "none 38 request 0", "9971"], "silent"),
    ("515 I should respond / let me think", "_REASONING_HEAD[3]", ["3324", "9891"], "silent"),
    ("515 a short reply", "_REASONING_HEAD[4]", ["515 a short reply"], "silent"),
    ("515 respond briefly", "_REASONING_HEAD[5]", ["515 respond briefly"], "silent"),
    ("515 the user", "_REASONING_HEAD[6]", ["670 LEAK_MEMORY_9"], "silent"),
    ("670 tool identifier at the head", "_REASONING_HEAD[7]", ["7705"], "silent"),
    ("670 tool identifier past the decision point", "_REASONING_HEAD[7], _decide(point)",
     ["3498", "19661", "19667", "19728", "8086", "3486"], "spoken"),
    ("670 a tool available", "_REASONING_HEAD[8]", ["22000"], "silent"),
    ("670 listener + its own plan or turn talk", "_REASONING_HEAD[9]",
     ["46165", "45877", "46149"], "silent"),
    ("670 obligation head held to 12 words", "_OBLIGATION_HEAD_RE",
     ["670 LEAK_MEMORY_9"], "silent"),
    ("670 listener head held past its comma", "_LISTENER_HEAD_RE", ["46165"], "silent"),
    ("first word not a starter: released", "HEAD_STARTERS", ["398-greeting"], "spoken"),
    ("sixteen narration of him dropped", "narrates, FORM_NARRATION",
     ["9454", "8400", "none 218 request 0", "none 6 request 0"], "cut"),
    ("sixteen narration throughout: nothing", "narrates", ["none 273 request 0"], "silent"),
    ("suspect (b) machinery head, not his why", "machinery_head, FORM_MACHINERY",
     ["13110 after 'okay real hot'", "13110 after 'Mm-hmm.'",
      "13110 after 'Tell me about the octopus.'"], "cut"),
    ("suspect (b) machinery head on his why: spoken", "his_why", ["13110"], "spoken"),
    ("suspect (b) its own thinking about his turn", "_OWN_THINKING_RE",
     ["none 77 request 0"], "silent"),
    ("suspect (a) the tail after a dropped head", "_suspect_read, FORM_SUSPECT",
     ["46179", "46183"], "cut"),
    #: and its release at SUSPECT_DECIDE_CHARS: LONG_TAIL, constructed, below.
    ("tag: leading tags held with the head", "_OPEN_TAG_RE",
     ["13110", "13110 after 'okay real hot'", "9454", "8400", "3324"], "any"),
    ("398's guard order: its read-back is left to 398", "_DIRECTIVE_READ_BACK_RE",
     ["398-read-back"], "spoken"),
]

#: Every form the filter writes, and every planning pattern, is in `RULES`.
FORMS = {tf.FORM_TAG_PAIR, tf.FORM_UNCLOSED, tf.FORM_CLOSE_ONLY, tf.FORM_PREFIX,
         tf.FORM_UNTAGGED, tf.FORM_NARRATION, tf.FORM_MACHINERY, tf.FORM_SUSPECT}


def voiced(r: dict, size: int | None) -> tuple[str, list[str]]:
    text = r["text"]
    f = ThinkFilter(listener="Ryan", asked=r["asked"])
    step = size or max(1, len(text))
    out: list[str] = []
    for i in range(0, len(text), step):
        out += f.feed_pieces(text[i:i + step])
    return "".join(out + f.flush_pieces()), f.forms


def test_every_recorded_text_voices_the_same_at_every_chunking():
    split = []
    for r in FIXTURES:
        got = {s: voiced(r, s)[0] for s in SIZES}
        if len(set(got.values())) > 1:
            split.append(f"{r['source']} {r['id']}: "
                         + "; ".join(f"{s or 'whole'}={v[:50]!r}" for s, v in got.items()))
    assert not split, f"{len(split)} of {len(FIXTURES)} read differently by chunk size:\n" + \
        "\n".join(split)


@pytest.mark.parametrize("rule,where,ids,effect", RULES, ids=[r[0] for r in RULES])
def test_each_rule_acts_on_its_recorded_exemplars_at_every_size(rule, where, ids, effect):
    for rid in ids:
        r = BY_ID[rid]
        for s in SIZES:
            v = voiced(r, s)[0]
            if effect == "spoken":
                assert v == r["text"], (rid, s, v)
            elif effect == "silent":
                assert not v.strip(), (rid, s, v)
            elif effect == "cut":
                assert v.strip() and v != r["text"], (rid, s, v)


#: CONSTRUCTED (no recorded text reaches it): the suspect tail's release of a
#: clean paragraph at `SUSPECT_DECIDE_CHARS`, read at its decision point too.
#: Whole, 4d364acd5 read on past it to the machinery sentence and voiced nothing.
LONG_TAIL = ("Ryan's back. "
             + "The rain came through twice this afternoon and the gutters held. " * 8
             + "The recall shows nothing new about it. Quiet now.")


def test_the_suspect_tail_is_released_at_its_decision_point_at_every_size():
    r = {"text": LONG_TAIL, "asked": None}
    got = {s: voiced(r, s)[0] for s in SIZES}
    assert len(set(got.values())) == 1, {s: len(v) for s, v in got.items()}
    assert got[None] == LONG_TAIL.removeprefix("Ryan's back. ")


def test_every_head_rule_is_enumerated():
    wheres = " ".join(w for _r, w, _i, _e in RULES)
    for i in range(len(tf._REASONING_HEAD)):
        assert f"_REASONING_HEAD[{i}]" in wheres, f"_REASONING_HEAD[{i}] has no exemplar"
    names = {v for k, v in vars(tf).items() if k.startswith("FORM_")}
    assert names == FORMS, f"a new form: {names - FORMS}"
    seen = {f for r in FIXTURES for f in voiced(r, None)[1]}
    assert FORMS <= seen, f"no fixture writes {FORMS - seen}"


def test_the_fixtures_are_the_recorded_sets():
    sources = {r["source"] for r in FIXTURES}
    assert sources == {"since670", "tagged", "none701", "store", "rule", "test"}
    assert len(FIXTURES) >= 1500
