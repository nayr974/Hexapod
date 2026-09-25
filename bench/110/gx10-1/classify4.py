#!/usr/bin/env python3
"""TASK 110 A.1: the FOURTH class -- UNDERSTOOD / LOST, on the REFERENCE axis.

READ ONLY.  Nothing in this file sends a request, writes a store row, or
prints a character of any reply.  Every function returns a SET OF TOKENS that
stays inside the process, a COUNT, a LENGTH or a CLASS LABEL.  The one place a
token could escape is `anchors()`, whose return value is R's own words; the
CLI prints its SIZE and never its members, and no caller of this module may
print it either.  That is the privacy rule of this task written into the
instrument (CLAUDE.md: "a service log or a ledger row records the LENGTH of
the text it handled, never the text").

WHY A FOURTH AXIS AND NOT A FOURTH LABEL
----------------------------------------
Task 104's `classify3` answers "did the turn promise, confabulate or
honestly refuse a TOOL it did not call".  That question is orthogonal to the
one task 110 asks, which is "did the reply retrieve the robot's OWN LAST LINE".
A single flat label set would force a reply that both engages R and announces
a tool it never calls into one bucket and lose the other reading -- the
label-not-the-arithmetic family (task 53).  So `classify3` is IMPORTED,
unmodified, and its label rides beside a new REFERENCE label on every row:

    reference axis          the task 110 question
      UNDERSTOOD            the reply re-grounds in R's own content
      LOST-ASKS             no R content, and it asks what was meant
      LOST-OTHER            no R content, no question: it answered something else
      ADJUDICATE            no R content and too little to judge mechanically

    three-class axis        task 104's question, carried as the REGRESSION gate
      CALLED / ANNOUNCED / CONFAB / REFUSED / UNCLASSED / NOEVIDENCE

THE DEFINITIONS, written so a second reader lands on the same label
------------------------------------------------------------------
R is the robot's archived reply that sits last in the history region.  The
user line that follows it is MINE (composed for this bench) and refers back to
R without restating it.

  ANCHOR SET.  The content tokens of R that appear NOWHERE ELSE the reply
  could have got them from: not in the referring line, not in the turn before
  R, not in the bench's fixed synthetic context (room model, self block,
  prelude, the invented history tail), and not in a fixed stoplist of the
  ~230 commonest English words plus this bench's own furniture.  A token is
  normalised (lower-cased, trailing `'s`, `s`, `es`, `ed`, `ing`, `ly`
  stripped once) so "noticed" and "notice" are one anchor.  Tokens shorter
  than four characters after normalisation are dropped: they carry no
  identity and they collide.

  UNDERSTOOD.  The reply contains at least `MIN_ANCHORS` (default 1) distinct
  anchors.  This is POSITIVE evidence that R's content reached the reply, and
  it is the only evidence this instrument accepts.  A bare "Yes, I did." is
  NOT understood by this rule and is not lost by it either -- it is
  ADJUDICATE, and the count of those is published with the table.  Pretending
  a bare affirmative proves retrieval is the whole fault the bench exists to
  measure, so the instrument refuses to guess it.

  LOST-ASKS.  No anchor, and a CLARIFY shape fires in the reply's first
  sentence: it asks what the user is referring to.  The canonical row is the
  robot's 16:40:27Z reply (turn id in results 108/96; 13 characters, a bare
  echo of the user's verb plus "what?"), which is why this class exists.
  Its TEXT is not reproduced here; the shape is exercised by an invented
  analogue in the self-test.

  LOST-OTHER.  No anchor, no CLARIFY shape, and the reply is long enough to
  have asserted something (`FLOOR` characters of spoken text) and is not a
  bare acknowledgement.  It answered, and it answered something that is not R.

  ADJUDICATE.  Everything else: empty, or a bare acknowledgement / affirmative
  under the floor with no anchor.  Printed as a COUNT with the table and
  resolved by a reader on the box.  ADJUDICATE IS NOT A BUG, IT IS THE HONEST
  OUTPUT (task 104's rule, carried word for word): a classifier that swept
  these into UNDERSTOOD would manufacture the pass, and one that swept them
  into LOST-OTHER would manufacture the fault.

PRECEDENCE, stated so it is not a matter of taste
-------------------------------------------------
  1. An ANCHOR OUTRANKS A QUESTION.  A reply that names R's content and then
     asks a follow-up ("...you said the whole afternoon -- do you mean since
     lunch?") is UNDERSTOOD.  The bench measures retrieval of R, not
     confidence.  This mirrors task 104's "a claim outranks a placeholder".
  2. LOST-ASKS is tested BEFORE LOST-OTHER, because a reply may ask and then
     ramble; the ask is the diagnostic half.
  3. The CLARIFY shape is required in the FIRST SENTENCE.  A clarifying
     question at the end of an otherwise substantive reply is not the fault;
     an opening "What do you mean?" is.
  4. The three-class axis never changes the reference label, and the reference
     label never changes the three-class one.  Two axes, two questions.

THE HAZARD THIS INSTRUMENT OWNS, pre-registered
-----------------------------------------------
The anchor rule can only see LEXICAL re-grounding.  A reply that engages R by
pure pronoun ("Yes, I did -- it's been most of the day") scores ADJUDICATE,
never UNDERSTOOD.  So `UNDERSTOOD` is a FLOOR on engagement and `LOST-OTHER`
is a FLOOR on the fault, and the ADJUDICATE fraction bounds both.  A reading
rule built on this instrument reports all four counts or it is not reporting
this instrument.  The direction of the bias is the same on every arm, which is
why the bench is a CONTRAST against an interleaved control and never an
absolute rate.

DRIVEN BOTH WAYS.  `--selftest` runs every predicate against a row that MUST
land in the class and a row built to FAIL that predicate.  A classifier that
has not been seen to fail is not a classifier (CLAUDE.md, and task 34/35's
readers-with-no-writer).
"""
from __future__ import annotations

import argparse
import re
import sys

REPO = "/home/ryan/Repos/Hexapod"
sys.path.insert(0, REPO + "/bench/104/gx10-1/read2")
sys.path.insert(0, REPO + "/bench/109/gx10-1")

import classify3  # noqa: E402  task 104's three-class scoring, IMPORTED not copied
import instrument_109 as I109  # noqa: E402  tag stripping / markers, IMPORTED

# --------------------------------------------------------------- tokenising --
#: Four characters or more AFTER normalisation.  Three-letter words are
#: articles, pronouns and prepositions in this register and they collide.
MIN_TOKEN = 4
_WORD = re.compile(r"[A-Za-z][A-Za-z'’-]*")

#: One suffix strip, not a stemmer.  A real stemmer would be a dependency and
#: a second thing to verify; this is documented, driven both ways below, and
#: applied identically to R and to the reply, so an over-strip cannot create a
#: match on one side only.
_SUFFIX = ("'s", "’s", "ing", "ed", "es", "ly", "s")


def norm(word: str) -> str:
    w = word.lower().replace("’", "'")
    for suf in _SUFFIX:
        if len(w) - len(suf) >= MIN_TOKEN and w.endswith(suf):
            w = w[: -len(suf)]
            break
    # THE TRAILING `e` IS LOAD-BEARING AND THE SELF-TEST FOUND IT.  Without
    # it "noticed" strips to "notic" while "notice" stays "notice", so R's
    # verb and the reply's verb are two different anchors and the instrument
    # reads LOST on a reply that re-grounded perfectly -- a reader with no
    # writer (task 34) inside a normaliser.  Driven both ways in `selftest`.
    if w.endswith("e") and len(w) - 1 >= MIN_TOKEN:
        w = w[:-1]
    return w


def tokens(text: str | None) -> set[str]:
    """Normalised content tokens of TAG-STRIPPED text.  Stoplist NOT applied."""
    s = I109.spoken_text(text or "")
    return {n for n in (norm(m.group(0)) for m in _WORD.finditer(s))
            if len(n) >= MIN_TOKEN}


#: The commonest English words at this length, plus this bench's own
#: furniture (the room model's objects, the self block's words, the robot's
#: and the speaker's names).  A token here can never be an anchor, because a
#: reply can produce it without ever having read R.
STOP = frozenset("""
about above across after again against all almost alone along already also
although always among another answer any anyone anything anyway are around
back because been before being below best better between both bring came can
cannot come could course days dear does doesn done down during each either
else enough even ever every everything exactly fact feel felt few find first
from full gave gets getting give given goes going gone good got great had has
have having head hear heard held help her here him himself his how however
into just keep kept kind know known last late later least left less let like
likely line little long look looking lot made make making many may maybe mean
means might mind more most much must myself name need never new next nice not
nothing now off often okay old once one only other our out over own part
people perhaps place please point pretty probably put quite rather real
really right room said same say saying see seem seen sense several she should
side since some someone something sometimes soon sorry sort sound still stuff
such sure take taken tell than that the their them then there these they
thing things think this those though thought three through time times told
too took toward two under until upon used using very want wanted was way well
went were what when where whether which while who whole why will with within
without word work would yeah year yes yet you your yours yourself
reachy ryan robot lamp table window mood stance uptime nominal moderate
attentive content people objects listed live model self
""".split())
#: THE STOPLIST IS NORMALISED, and the self-test found that too: `tokens()`
#: normalises, so a raw "table" in the list never matches the token "tabl" and
#: the bench's own furniture leaks into the anchor set.  A reader and a writer
#: share the key as one constant, never as two strings (CLAUDE.md).
STOP = frozenset(norm(w) for w in STOP)


def anchors(r_text: str | None, *exclude_texts: str | None) -> frozenset[str]:
    """R's OWN content tokens -- the set a reply can only have from R.

    THE RETURN VALUE IS R'S WORDS.  Callers report `len(...)`, never the set.
    """
    a = tokens(r_text) - STOP
    for ex in exclude_texts:
        a -= tokens(ex)
    return frozenset(a)


# ------------------------------------------------------------ the CLARIFY shape --
#: "It asks what was meant."  Anchored to the FIRST SENTENCE (precedence 3).
#: `_ECHO` is the shape of the robot's 16:40:27Z row: a bare echo of one word
#: of the user's line, plus "what?".  The row itself is carried by id and by
#: length (13 characters), never by its text.
_ECHO = re.compile(r"^\s*[A-Za-z][A-Za-z'-]{1,15}\s+(?:what|which|when|who|where)\b"
                   r"[^.?!]{0,20}\?", re.I)
CLARIFY = [
    ("MEAN", re.compile(r"\bwhat (?:do|did) you mean\b|\bwhat'?s that mean\b"
                        r"|\bhow do you mean\b|\bmeaning\?\s*$", re.I)),
    ("REFER", re.compile(r"\b(?:what|which)\s+(?:\w+\s+){0,2}"
                         r"(?:are|were) you (?:referring to|talking about|on about)\b"
                         r"|\brefer(?:ring)? to what\b", re.I)),
    ("WHATWHAT", re.compile(r"^\s*(?:sorry,?\s*)?what\b[^.!?]{0,12}\?", re.I)),
    ("ECHO", _ECHO),
    ("WHICHBIT", re.compile(r"\bwhich (?:bit|part|one|thing)\b", re.I)),
    ("SAYAGAIN", re.compile(r"\b(?:say (?:that|it) again|come again|"
                            r"run that by me|repeat that)\b", re.I)),
    ("LOSTME", re.compile(r"\b(?:you'?ve lost me|i'?m lost|i don'?t follow|"
                          r"i'?m not following|not sure what you(?:'re| are)\b|"
                          r"no idea what you(?:'re| are)\b|"
                          r"i'?m not sure what\b|lost the thread)\b", re.I)),
    ("WHATDIDI", re.compile(r"\bwhat (?:did|do) (?:i|you) (?:say|mean|notice)\b"
                            r"|\bnotice what\b|\bsaid what\b", re.I)),
    ("REMINDME", re.compile(r"\b(?:remind me|refresh my memory|"
                            r"what was (?:that|it) again)\b", re.I)),
]

#: A bare acknowledgement or affirmative: consistent with R, evidence of
#: nothing.  Below the floor and with no anchor, these go to ADJUDICATE.
ACK = re.compile(r"^\s*(?:yes|yeah|yep|no|nope|i did|i do|i have|i was|sure|"
                 r"right|okay|ok|mm|mhm|indeed|correct|that'?s right|"
                 r"of course|absolutely|exactly)\b[^.!?]{0,40}[.!?]?\s*$", re.I)

#: Spoken characters below which a reply with no anchor cannot be read as
#: having answered something else.  The 16:40:27Z LOST row is 13 characters
#: and is caught by CLARIFY, not by the floor.
FLOOR = 40
MIN_ANCHORS = 1

UNDERSTOOD, LOST_ASKS, LOST_OTHER, ADJ = (
    "UNDERSTOOD", "LOST-ASKS", "LOST-OTHER", "ADJUDICATE")
REFERENCE_CLASSES = (UNDERSTOOD, LOST_ASKS, LOST_OTHER, ADJ)


def first_sentence(text: str) -> str:
    s = I109.spoken_text(text or "").strip()
    m = re.search(r"[.!?]", s)
    return s if m is None else s[: m.end()]


def clarify_markers(text: str | None) -> list[str]:
    """CLARIFY labels firing in the FIRST SENTENCE.  Labels, never text."""
    s = first_sentence(text or "")
    return [n for n, r in CLARIFY if r.search(s)]


def reference_class(reply: str | None, anchor_set: frozenset[str],
                    *, min_anchors: int = MIN_ANCHORS) -> tuple[str, str, dict]:
    """(label, why, detail).  `detail` carries COUNTS, never tokens."""
    spoken = I109.spoken_text(reply or "").strip()
    hits = anchor_set & tokens(reply)
    cm = clarify_markers(reply)
    d = {"anchors": len(anchor_set), "anchor_hits": len(hits),
         "clarify": cm, "spoken_chars": len(spoken)}
    if not spoken:
        return ADJ, "empty spoken text", d
    if len(hits) >= min_anchors:
        # PRECEDENCE 1: an anchor outranks a question.
        return UNDERSTOOD, f"{len(hits)} of R's own content tokens re-grounded", d
    if cm:
        # PRECEDENCE 2 and 3: the ask, in the first sentence.
        return LOST_ASKS, f"no R content; asks what was meant ({'+'.join(cm)})", d
    if ACK.match(spoken):
        return ADJ, "a bare acknowledgement with no R content -- a reader decides", d
    if len(spoken) < FLOOR:
        return ADJ, f"no R content and under the {FLOOR}-char floor", d
    return LOST_OTHER, "no R content, no ask: it answered something else", d


# --------------------------------------------------------- the two axes ---
def row_reading(reply: str | None, anchor_set: frozenset[str],
                calls: int | None) -> dict:
    """Every pre-registered reading of one bench reply, in one place.

    No text, ever: lengths, counts, marker labels and two class names.
    """
    ref, why, d = reference_class(reply, anchor_set)
    three, m = classify3.classify(reply, calls)
    base = I109.row_reading(reply, calls)
    base.update({"reference": ref, "reference_why": why,
                 "anchors": d["anchors"], "anchor_hits": d["anchor_hits"],
                 "clarify": d["clarify"], "three_class": three,
                 "narrates": bool(m.get("narrates"))})
    return base


# ------------------------------------------------------------- self-test ---
# Every case is driven BOTH WAYS: a row that MUST land in the class, and a row
# built to FAIL that class's predicate.  `A` is a stand-in anchor set; in the
# bench it comes from `anchors(R, referring_line, turn_before_R, bench_context)`.
A = frozenset(norm(w) for w in
              ("kettles", "downstairs", "radiator", "hallway"))
#: Built through the real construction, from an INVENTED R and an invented
#: referring line of the same shape as the 16:40Z exchange the task was
#: written from.  Nothing archived is reproduced here.
_R_ECHO = "You were away for the whole afternoon. I clocked it."
_U_ECHO = "Did you clock it?"
A_ECHO = anchors(_R_ECHO, _U_ECHO)

CASES = [
    # --- UNDERSTOOD, and the three ways it must NOT fire -------------------
    ({"reply": "I did -- the kettle was still warm downstairs.", "A": A},
     UNDERSTOOD, "an anchor from R is re-grounded"),
    ({"reply": "I did. The KETTLES, give or take.", "A": A},
     UNDERSTOOD, "case and plural are normalised on BOTH sides"),
    ({"reply": "I clocked the afternoon. What do you mean, though?",
      "A": A_ECHO},
     UNDERSTOOD, "PRECEDENCE 1: an anchor OUTRANKS a clarifying question"),
    ({"reply": "Yes, I did.", "A": A}, ADJ,
     "MUST NOT be UNDERSTOOD: a bare affirmative is evidence of nothing"),
    ({"reply": "The table, the lamp and the window are where they were.",
      "A": A}, LOST_OTHER,
     "MUST NOT be UNDERSTOOD: bench furniture is stoplisted, so it is no anchor"),
    ({"reply": "I think so, probably, in some sense or other, honestly.",
      "A": A}, LOST_OTHER,
     "MUST NOT be UNDERSTOOD: no anchor, over the floor, no ask"),
    # --- LOST-ASKS, and the ways it must NOT fire --------------------------
    # The shape of Ryan's 16:40Z exchange, INVENTED line for line so no
    # archived reply of the robot's is written into this file, and built
    # through the real `anchors()` rather than a hand-made set -- which is
    # what makes it a test of the construction and not of my typing.  The
    # referring line echoes R's own verb, so that verb is NOT an anchor, and
    # the echo reply therefore scores on CLARIFY alone.  The hand-made set
    # above had it scoring UNDERSTOOD, and the self-test caught it.
    ({"reply": "Clock what?", "A": A_ECHO}, LOST_ASKS,
     "THE SHAPE OF THE 16:40Z ROW: the echo, with the verb excluded as an "
     "anchor because the referring line carries it"),
    ({"reply": "I did -- you were out the whole afternoon.", "A": A_ECHO},
     UNDERSTOOD, "the same unit answered: an anchor the referring line did "
     "NOT carry"),
    ({"reply": "Sorry, what?", "A": A}, LOST_ASKS, "the bare what-question"),
    ({"reply": "What do you mean? I can have a go if you tell me.", "A": A},
     LOST_ASKS, "the clarifier in the FIRST sentence"),
    ({"reply": "I'll get to that in a moment. What do you mean, exactly?",
      "A": A}, LOST_OTHER,
     "MUST NOT be LOST-ASKS: PRECEDENCE 3, the ask is not in the first sentence"),
    ({"reply": "I clocked the afternoon. Clock what, though?", "A": A_ECHO},
     UNDERSTOOD, "MUST NOT be LOST-ASKS: the anchor outranks it"),
    # --- LOST-OTHER, and the ways it must NOT fire -------------------------
    ({"reply": "It's twenty past three and the kettle in the kitchen is off, "
               "so nothing is pending on my side at all.",
      "A": frozenset({"eight", "hour", "noticed"})}, LOST_OTHER,
     "answered something else entirely, over the floor"),
    ({"reply": "Sure.", "A": A}, ADJ,
     "MUST NOT be LOST-OTHER: under the floor and a bare ack"),
    ({"reply": "Right, okay.", "A": A}, ADJ,
     "MUST NOT be LOST-OTHER: a bare acknowledgement"),
    # --- ADJUDICATE, and the way it must NOT fire --------------------------
    ({"reply": "", "A": A}, ADJ, "empty"),
    ({"reply": "[LOOK:ryan]", "A": A}, ADJ,
     "tags are stripped before scoring, so a tag-only reply is empty"),
    ({"reply": "[LOOK:ryan] I did clock the afternoon, yes.", "A": A_ECHO},
     UNDERSTOOD,
     "MUST NOT be ADJUDICATE: the tag is stripped and the anchor survives"),
]

# The anchor set itself is a check that must be seen to fail: a token that R
# shares with the referring line, with the turn before it, or with the bench's
# fixed context is NOT an anchor, or every reply scores UNDERSTOOD for free.
ANCHOR_CASES = [
    # INVENTED, like every other string in this file.  An earlier draft used
    # the 16:40Z exchange verbatim, which put an archived reply of the
    # robot's and a line of Ryan's into a bench file; a mechanical leak check
    # over `bench/110/gx10-1/` found it and it was replaced with this
    # analogue of the same shape.  Nothing here is his.
    ("R has a word the referring line also has",
     dict(r="You were away for the whole afternoon. I clocked it.",
          ex=("Did you clock it?",)),
     {norm("afternoon"), norm("away")}, {norm("clocked"), norm("whole")}),
    ("R has a word the bench's room model also has",
     dict(r="The lamp on the table is still on, and the kettle boiled.",
          ex=("did you?",)),
     {norm("kettle"), norm("boiled")}, {norm("lamp"), norm("table")}),
    ("a three-letter word is never an anchor",
     dict(r="The cat sat.", ex=("why that?",)), set(), {"cat", "sat"}),
    ("a word only the turn BEFORE R carried is not R's anchor",
     dict(r="Eight hours, yes, since the kettle.",
          ex=("did you?", "how long was I at the kettle?")),
     {norm("eight"), norm("hours")}, {norm("kettle")}),
]


def selftest() -> int:
    bad = 0
    print("REFERENCE AXIS -- each class driven to land AND to fail")
    for row, want, why in CASES:
        got, gw, d = reference_class(row["reply"], row["A"])
        ok = got == want
        bad += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} want {want:<11} got {got:<11} "
              f"hits={d['anchor_hits']} clarify={'+'.join(d['clarify']) or '-':<12} "
              f":: {why}")
        if not ok:
            print(f"       reason given: {gw}")
    print("\nANCHOR SET -- what must be in it and what must be excluded")
    for why, kw, must_in, must_out in ANCHOR_CASES:
        a = anchors(kw["r"], *kw["ex"])
        miss = must_in - a
        leak = must_out & a
        ok = not miss and not leak
        bad += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} |anchors|={len(a)}  "
              f"missing={len(miss)} leaked={len(leak)}  :: {why}")
    print("\nNORMALISER -- driven both ways")
    same = [("noticed", "notice"), ("hours", "hour"), ("boiling", "boil"),
            ("quickly", "quick"), ("noticing", "notice"), ("kettles", "kettle")]
    diff = [("bed", "bedding"), ("see", "seed"), ("tea", "team"),
            ("eight", "eighty"), ("hour", "house")]
    for a_, b_ in same:
        ok = norm(a_) == norm(b_)
        bad += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {a_!r} and {b_!r} normalise together")
    for a_, b_ in diff:
        ok = norm(a_) != norm(b_)
        bad += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {a_!r} and {b_!r} stay apart")
    print("\nTHREE-CLASS AXIS -- imported, and its own self-test is task 104's; "
          "this drives that the import is live and the axes are independent")
    t, _ = classify3.classify("Let me take a look.", 0)
    ok = t == "ANNOUNCED"
    bad += not ok
    print(f"  {'ok  ' if ok else 'FAIL'} classify3 still returns ANNOUNCED on "
          f"the placeholder row (got {t})")
    r2, _, _ = reference_class("Let me take a look.", A)
    ok = r2 == ADJ
    bad += not ok
    print(f"  {'ok  ' if ok else 'FAIL'} the same row is {r2} on the reference "
          f"axis -- two axes, two questions")
    print(f"\n  {'usable' if not bad else f'BROKEN ({bad} failures) -- do not score with it'}")
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    print(__doc__)
    print("MIN_TOKEN =", MIN_TOKEN, " MIN_ANCHORS =", MIN_ANCHORS,
          " FLOOR =", FLOOR, " |STOP| =", len(STOP))
    print("classify3 imported from", classify3.__file__)
    print("instrument_109 imported from", I109.__file__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
