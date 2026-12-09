"""TASK 219 step 1: the want is the faculty's own words, resolved by the faculty.

**WHAT HAPPENED.** 213 forwarded the agenda item's `subject` into the remark's
frame as "this note of your own". For a loom or reverie item the subject IS the
curiosity key (`loom.agenda_items` sets `subject=key` under its own comment,
"the curiosity KEY ... and never the realization text"), and `Item.as_row`
stores `slug(subject)` -- so what reached the model was
`curiosity loom <11 hex>`: 26 characters, two spaces, no dots, no hyphens. The
robot read it for exactly what it was, said out loud that it "is a hash
identifier, not a real question", and deliberated about it for 1,085 characters
on the speaker. Live and firing when this was built: 7 of 7 post-213 `l4_words`
rows with `origin IN ('loom','reverie')` were `kind='words'` with
`subject_chars=26`.

**THE TWO PREMISES THAT WERE MEASURED FALSE, and this file is built around
them rather than through them** (gx10-1's step 0, 2026-10-17 22:12Z):

* `meta` IS NOT PERSISTED. `Item.as_row` wrote ten keys and `meta` was not one
  of them, so `loom.py`'s `meta={"curiosity_key": key}` died at the first
  `collect` and had no reader anywhere in the tree. A fix that joined on
  `meta.curiosity_key` would have had nothing to join.
* THE STORED SUBJECT CANNOT BE RESOLVED AND CANNOT BE MATCHED. `slug`
  (`common.py:156-161`) maps every non-alphanumeric run to one space, so which
  space was the dot after `curiosity` and which was the hyphen after `loom` is
  unrecoverable: no `state` lookup can resolve it, and no spelling imported
  from the writer can match it.

So the key travels as a PERSISTED FIELD (`Item.store_key`, written by `as_row`,
read by `from_row`, carried by `to_candidate`) and the note is resolved at the
act site by ONE faculty function beside the row's writer
(`mind.residents.note_for_key`). **There is no grammar matcher anywhere in this
landing**, and the refusal is structural: a key present and a note that did not
resolve is `NO_WANT_FRAME` plus a counted `want_unresolved`; no key at all
quotes the subject exactly as before, because becoming, intentions, rituals and
the spool have subjects that ARE words.

**THE FIXTURE IS BUILT THROUGH THE WRITERS.** `residents.arm_curiosity` writes
the curiosity row, `loom.agenda_items` builds the item, `as_row`/`from_row`
round-trip it, `to_candidate` crosses it and the real `MomentTask._decide`
makes the decision. Nothing here hand-builds a row: a fixture that writes a row
"as the writer writes one" while omitting a field is a fault this project hit
twice in the week this landed, and it is the exact fault that would hide this
one (an item without `store_key` is a legitimate state and reads as "no key").

**PRIVACY.** Fixture text only, invented here. `QUESTION` is shaped like a real
loom realization so the pin that forbids it on a row has something real to
catch; the arm id is this file's own. No live subject, no live question, no
agenda id and no transcript text appears anywhere in this file or its
assertions, and the reverse-apply arm asserts the pre-fix frame's CHARACTER
CLASSES rather than printing any key.
"""

from __future__ import annotations

import asyncio
import dataclasses
from typing import Any

import pytest
from brain.social import l4, rows
from brain.social import moment as moment_mod
from brain.social import perform as perform_mod
from brain.store import Store

from mind import agenda, loom, residents

#: THE ENGINE DOUBLE IS THE SIBLING FILE'S, for the reason that file states: it
#: writes the `runs` and `turns` rows the real engine writes, so
#: `deliver.await_terminal` -- which this path really calls and which is NOT
#: stubbed -- reads what it would really read.
from .test_social_l4 import SESSION, _SubmitEngine

AT = 1_791_000_000.0
WHO = "id:Ryan"
#: An arm id shaped like the live ones (`loom-` plus hex), so the slugged
#: subject this file reproduces is character-for-character the live shape: 26
#: chars, 2 spaces, 0 dots, 0 hyphens, which is what all 9 live items read.
ARM_ID = "loom-abc123def45"
#: A realization shaped like the robot's own, and the thing that must reach the
#: model. Invented here.
QUESTION = "Whether the tap he keeps forgetting is the one he mentioned on Tuesday."


def run(coro: Any) -> Any:
    return asyncio.run(coro)


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    return Store.open(tmp_path / "hexapod.db")


# ------------------------------------------------------- the fixture's writers


def _arm(store: Any, *, question: str = QUESTION, arm_id: str = ARM_ID) -> str:
    """THE ROW, THROUGH ITS WRITER. `arm_curiosity` is what writes `question`."""
    return residents.arm_curiosity(
        store, now=AT, faculty="loom", kind="loom", arm_id=arm_id, question=question,
        watch_terms=["tap"], refractory_s=600.0, expires_in_s=86400.0,
        person=WHO)


def _item(store: Any) -> agenda.Item:
    """THE ITEM, THROUGH ITS WRITER. `loom.agenda_items` reads `live_arms`."""
    items = loom.agenda_items(store, now=AT)
    assert len(items) == 1, f"the fixture's writers produced {len(items)} items"
    #: BRIEF 373: AS A `topic` ITEM, the keyed curiosity item's shape since
    #: 369 -- an item of origin loom is never due and never a candidate. The
    #: key, the subject and everything else are the builder's own.
    return dataclasses.replace(items[0], origin="topic")


def _round_trip(item: agenda.Item) -> tuple[dict[str, Any], agenda.Item]:
    """`as_row` then `from_row`: the trip every item really makes, because
    `collect` rewrites the whole state row every ten minutes and the act site
    only ever sees what came back."""
    row = item.as_row(now=AT)
    back = agenda.from_row(row)
    assert back is not None, "the row the writer wrote did not make an item"
    return row, back


def _decision(store: Any, row: dict[str, Any]) -> dict[str, Any]:
    """THE REAL GATE, through the real `to_candidate` and the real `_decide`.

    THE ONE THING RAISED IS THE PRICE. A loom item is worth 5.0
    (`agenda.VALUE_BY_ORIGIN`) and rung 4's floor refuses that, so the
    candidate `to_candidate` authored is re-priced to an obligation's 30.0 and
    NOTHING ELSE about it is touched -- `meta`, where `store_key` rides, is the
    crossing's own output and is never rewritten here. Hand-building a decision
    dict instead would make this arm pass on a build where `_decide` dropped
    the key, which is the half of the wire that was missing in 213.
    """
    candidate = agenda.to_candidate(row, now=AT)
    assert candidate is not None
    priced = dataclasses.replace(candidate, value=30.0)
    clock = [1000.0]
    scene = moment_mod.Moment(store, clock=lambda: clock[0], wall=lambda: AT)
    gate = moment_mod.Gate(store, scene, clock=lambda: clock[0],
                           wall=lambda: AT, rng=None)
    task = moment_mod.MomentTask(store, scene, clock=lambda: clock[0], gate=gate)
    decision = task._decide(priced, episode="e1", present=[WHO],
                            opening=None, speaking=False)
    assert decision is not None, "the gate refused the fixture's own candidate"
    return decision


def _perform(store: Any, decision: dict[str, Any], *, said: str = "That tap, again."):
    engine = _SubmitEngine(store, said)
    result = run(perform_mod.perform(
        decision, store=store, engine=engine, speech_enabled=True,
        rest_factor=0.0, tts_ok=lambda: True, session_id=SESSION, now=AT))
    return result, engine


def _frame_of(engine: Any) -> str:
    assert len(engine.turns) == 1, "exactly one Tier A call per remark"
    return engine.turns[0].system_context or ""


def _words_rows(store: Any) -> list[dict[str, Any]]:
    out = []
    for row in store.query("ledger", where={"source": rows.SOURCE}, order="id"):
        payload = row.get("json") if isinstance(row, dict) else None
        if isinstance(payload, dict) and payload.get("job") == rows.L4_WORDS:
            out.append(payload)
    return out


# ------------------------------------------------- (a) the key, as a field


def test_the_writers_put_the_FACULTYS_EXACT_KEY_on_the_item_and_the_row(store):
    """ARM (a). The field exists, the writers set it, and it survives the trip.

    **WHAT REDS THIS:** `loom.agenda_items` not passing `store_key=key`;
    `as_row` not writing it (the pre-fix state, where ten keys were written and
    `meta` was dropped); `from_row` not reading it back.

    And the second assertion is the whole reason the field had to exist: the
    STORED SUBJECT is the slug of the same string and is not the string.
    """
    key = _arm(store)
    item = _item(store)
    assert item.store_key == key, "the producing faculty's key is not on the item"

    row, back = _round_trip(item)
    assert row["store_key"] == key, "`as_row` did not persist the key"
    assert back.store_key == key, "`from_row` did not read the key back"

    #: THE SLUG IS NOT THE KEY, and this is the live shape: 26 chars, 2 spaces,
    #: 0 dots, 0 hyphens -- which is what all 9 live agenda items read.
    assert row["subject"] != key
    assert row["subject"].count(".") == 0 and row["subject"].count("-") == 0, (
        "the stored subject must be the SLUG -- if it keeps its dot and hyphen "
        "then `slug` changed and this whole landing's premise needs re-reading")
    assert row["subject"].count(" ") == 2

    #: AND THE ID DID NOT MOVE. `ident()` is `origin:target:slug(subject)`; a
    #: field that entered it would rename every item, orphan every entry in the
    #: `raised` map and re-key the upsert.
    assert agenda.Item(subject=item.subject, origin=item.origin,
                       target=item.target,
                       best_moment=item.best_moment).ident() == item.ident()


def test_a_row_written_BEFORE_THE_FIELD_EXISTED_is_tolerated_and_is_not_a_refusal(store):
    """ARM: the pre-219 row. Absent key -> quotes its subject, no raise, no count.

    All 9 items live when this landed were written without this key (measured
    read-only on gx10-1, 10 key names across all 9). An absent field must read
    as "this item carries no key" -- NOT as "a key that would not resolve",
    which would refuse every pre-existing item, and not as an exception, which
    would stop the agenda answering.

    **WHAT REDS THIS:** `from_row` reading `row["store_key"]` directly (KeyError
    on every pre-219 row); a non-empty default; or `want_reason` treating absent
    as unresolved. The transitional exposure this arm pins is deliberate and
    recorded: a pre-219 loom row goes on quoting its slugged subject until the
    next `collect` rewrites it through `as_row`, which is ten minutes.
    """
    _arm(store)
    row, _ = _round_trip(_item(store))

    #: THE PRE-219 ROW IS THIS ROW WITHOUT THE FIELD. Built by DELETING the key
    #: from what the writer wrote, not by typing a dict: a hand-written row
    #: would also be missing whatever else `as_row` grew since, and would pass
    #: while the real old rows failed.
    old = {k: v for k, v in row.items() if k != "store_key"}
    assert "store_key" not in old

    back = agenda.from_row(old)
    assert back is not None, "a row written before the field raised or was skipped"
    assert back.store_key == ""

    candidate = agenda.to_candidate(old, now=AT)
    assert candidate is not None
    assert candidate.meta.get("store_key") == ""

    assert l4.want_reason(note="", store_key=back.store_key) == "", (
        "an item with no key must not be counted as a want that failed to "
        "resolve: it is an item with nothing to resolve")
    frame = l4.words_frame(subject=candidate.meta.get("subject", ""),
                           origin="loom", why="opening",
                           note="", store_key=back.store_key)
    assert candidate.meta.get("subject", "") in frame, (
        "a keyless item must quote its subject exactly as before 219")
    assert l4.NO_WANT_FRAME not in frame


# --------------------------------------- (b) the note, resolved by one function


def test_the_resolver_returns_the_ROWS_OWN_QUESTION_bounded_and_nothing_on_a_miss(store):
    """ARM (b): the one resolver, its bound, and every shape of miss.

    **WHAT REDS THIS:** a resolver that reads a field other than `question`; one
    that returns the key, or the row, on a miss; one that resolves a key outside
    its own namespace (which would make the note's provenance whatever the
    caller passed); and the bound, which is driven by a question longer than it.
    """
    key = _arm(store)
    assert residents.note_for_key(store, key) == QUESTION

    #: THE BOUND, driven. 320 was read from the live distribution (n=98, median
    #: 135, p95 279, max 292, so it truncates 0 of 98) and the write side is
    #: 2,000, which is why a bound is needed at all.
    long_key = _arm(store, arm_id="loom-ffffffffff1", question="x" * 2000)
    bounded = residents.note_for_key(store, long_key)
    assert len(bounded) == residents.NOTE_CHARS == 320
    assert residents.NOTE_CHARS < 2000, (
        "a bound at or above the write side's truncation is not a bound")

    #: THE MISSES, each returning "" and none of them raising.
    assert residents.note_for_key(store, "curiosity.loom-nosuchrow") == ""
    assert residents.note_for_key(store, "") == ""

    #: THE NAMESPACE GUARD, DRIVEN BY A ROW THAT WOULD RESOLVE WITHOUT IT. The
    #: first version of this arm passed `mind.agenda`, whose row has no
    #: `question` field -- so it returned "" with the guard REMOVED too, and the
    #: assertion could not fail. A foreign row with a `question` in it is the
    #: only input that tells the guard apart from the field check below it, and
    #: a foreign row is foreign by definition, which is why it is written
    #: through the store rather than through a faculty's writer.
    store.set("state", "someone.elses.row",
              {"json": {"question": "a question from a row this module does not own"}},
              writer="tests.rules.test_social_want_resolved_from_the_faculty")
    assert residents.note_for_key(store, "someone.elses.row") == "", (
        "the resolver read a row outside its own namespace, which makes the "
        "note's provenance whatever the caller happened to pass")

    #: A ROW WITH NO `question`, WRITTEN THROUGH THE WRITER that writes these
    #: rows, so this is a real row and not a hand-made one.
    residents._write(store, key, {"status": "open", "origin": "loom"})
    assert residents.note_for_key(store, key) == ""


def test_the_frame_quotes_THE_ROBOTS_OWN_QUESTION_and_never_the_slugged_key(store):
    """**THE DEFECT, STATED AS THE PROPERTY THAT WAS MISSING**, end to end
    through the real writers, the real crossing, the real gate and the real
    `perform`.

    **WHAT REDS THIS:** `moment._decide` not copying `store_key` off the
    candidate; `perform._words` not resolving it; `l4.words` accepting `note`
    and dropping it; `words_frame` quoting `subject` for a keyed item. Each of
    those is a real link in the wire that 213 left out.
    """
    key = _arm(store)
    row, _ = _round_trip(_item(store))
    decision = _decision(store, row)

    #: THE DECISION CARRIES THE KEY AND NOT THE QUESTION: resolution happens at
    #: the act site, so the gate's own dict stays what 158 D3 declared it to be.
    assert decision.get("store_key") == key
    assert QUESTION not in str(decision)

    result, engine = _perform(store, decision)
    assert result["performed"] is True, result
    frame = _frame_of(engine)

    assert QUESTION in frame, (
        "the frame still does not contain the robot's own words for the want "
        "it is being asked to speak")
    assert row["subject"] not in frame, (
        "THE DEFECT: the slugged key reached the model as the thing the robot "
        "had been meaning to say")
    assert key not in frame, "the key itself must never be formatted into a prompt"
    assert l4.NO_WANT_FRAME not in frame
    assert frame.endswith(l4.WORDS_FRAME), (
        "the two outs must survive: a frame that carries the want and loses "
        "STAY_SILENT has traded one defect for a worse one")


def test_the_path_resolves_through_the_ONE_faculty_function(store, monkeypatch):
    """There is EXACTLY ONE RESOLVER and the act site uses it.

    Asserted by replacing `residents.note_for_key` and watching the sentinel
    reach the frame: a second spelling in `brain`, or a local fallback that read
    the row itself, would survive this patch and this arm reds on it. Grepping
    for a second reader could not say this -- a search of two of the three
    places a reader can live returns a clean true result with no signal about
    its own coverage.

    **WHAT REDS THIS:** any `brain`-side read of the curiosity row.
    """
    sentinel = "the one resolver was called"
    seen: list[tuple[Any, str]] = []

    def fake(store_arg, key_arg, **kw):
        seen.append((store_arg, key_arg))
        return sentinel

    key = _arm(store)
    monkeypatch.setattr(residents, "note_for_key", fake)
    row, _ = _round_trip(_item(store))
    _result, engine = _perform(store, _decision(store, row))

    assert seen and seen[0][1] == key, (
        "`perform` did not hand the item's key to the faculty's resolver")
    assert sentinel in _frame_of(engine)
    assert QUESTION not in _frame_of(engine), (
        "the frame carried the question although the one resolver was replaced "
        "-- something else in `brain` is reading that row")


# ----------------------------- (c) the refusal is structural, and it is counted


def test_a_KEY_THAT_DID_NOT_RESOLVE_takes_NO_WANT_FRAME_and_is_counted(store):
    """ARM (c): key present, note unresolved -> `NO_WANT_FRAME` + `want_unresolved`.

    THE REFUSAL IS STRUCTURAL. Nothing here recognises the key's shape, its
    prefix or its faculty: the branch is "a key was carried and the note is
    empty". That is what makes it hold for a THIRD faculty that ships a key
    nobody taught this code about -- the property a grammar matcher could not
    have, since the stored subject is slugged and matches no imported spelling.

    **WHAT REDS THIS:** `words_frame` falling back to the subject when the note
    is empty (which is the live defect, so this arm is the defect's own guard);
    the row not carrying the count; or the count landing in `reason`, which
    `perform` reads as `spoke` -- that would stop `agenda.mark_raised` for every
    refused want, so the last assertion is a pin on 213's behaviour as much as
    on this one.
    """
    key = _arm(store)
    row, _ = _round_trip(_item(store))
    #: THE ROW IS MADE UNRESOLVABLE THROUGH ITS OWN WRITER, after the item was
    #: built from it -- which is the live sequence (the arm is archived, decayed
    #: or rewritten while an item that names it is still on the agenda).
    residents._write(store, key, {"status": "open", "origin": "loom"})
    assert residents.note_for_key(store, key) == ""

    decision = _decision(store, row)
    assert decision.get("store_key") == key
    result, engine = _perform(store, decision)
    frame = _frame_of(engine)

    assert l4.NO_WANT_FRAME in frame, (
        "a want that did not resolve must say there is nothing noted to say")
    assert row["subject"] not in frame and key not in frame, (
        "THE DEFECT, through the refusal branch: the slugged key was quoted "
        "because the note was empty")

    counted = _words_rows(store)
    assert len(counted) == 1, counted
    assert counted[0]["want"] == l4.WANT_UNRESOLVED == "want_unresolved"
    #: AND `reason` IS UNTOUCHED, so `spoke` is still the run's own outcome and
    #: the item's day is still spent by speech.
    assert counted[0]["reason"] == ""
    assert result["performed"] is True
    assert set(counted[0]) == set(rows.L4_ROW_KEYS), (
        set(counted[0]) ^ set(rows.L4_ROW_KEYS))


def test_a_want_that_RESOLVED_is_counted_as_resolved_and_the_gate_refusal_is_None(store):
    """The count's three readings: "", `want_unresolved`, and None.

    None is not a tidier "": it is a row of a job with no want at all, or a
    words row refused at the GATE before any frame existed. Folding it to ""
    would count every capped remark as a want that resolved fine -- the
    absent-reported-as-zero fault that has cost this repo a counter pair.

    **WHAT REDS THIS:** `want` defaulting to "" in `_record`; the gate-refusal
    site passing `want=`.
    """
    _arm(store)
    row, _ = _round_trip(_item(store))
    _result, _engine = _perform(store, _decision(store, row))
    resolved = _words_rows(store)
    assert len(resolved) == 1
    assert resolved[0]["want"] == ""

    #: THE GATE REFUSAL, driven through `pre_checks` with the knob off, which is
    #: the one words path that writes a row before a frame exists.
    engine = _SubmitEngine(store, "")
    run(l4.words(engine, store, enabled=False, rest_factor=0.0, asleep=False,
                 hold=None, tts_ok=lambda: True, session_id=SESSION,
                 agenda_id="loom:-:x", why="opening", now=AT))
    refused = [r for r in _words_rows(store) if r["admitted"] is False]
    assert refused, "the knob-off refusal wrote no row"
    assert refused[0]["want"] is None, (
        "a row refused before a frame existed must not claim the frame carried "
        "a want that resolved")


def test_an_item_with_NO_KEY_quotes_its_subject_EXACTLY_AS_BEFORE_219():
    """ARM: becoming, intentions, rituals, the spool. Their subjects ARE words.

    Asserted as BYTE EQUALITY with the pre-219 call, which is the only way to
    say "exactly as today": an assertion that the subject merely appears would
    pass on a frame that had grown a clause for these items too.

    **WHAT REDS THIS:** any new clause, tag or wording on the keyless branch;
    `words_frame` requiring a key; a `note` leaking into this branch.
    """
    #: `Item` IS the writer for these faculties -- `becoming.agenda_items`,
    #: `intentions.agenda_items` and `rituals.agenda_items` each construct one
    #: exactly like this, with no key, and their subjects are readable English.
    item = agenda.Item(subject="the dripping kitchen tap he keeps forgetting",
                       origin="becoming", target=WHO, why="opening")
    row = item.as_row(now=AT)
    back = agenda.from_row(row)
    assert back is not None and back.store_key == "", (
        "a faculty that points at no row must carry no key")

    before = l4.words_frame(subject=row["subject"], origin="becoming", why="opening")
    after = l4.words_frame(subject=row["subject"], origin="becoming", why="opening",
                           note="", store_key=back.store_key)
    assert after == before
    assert row["subject"] in after
    assert l4.NO_WANT_FRAME not in after

    #: AND A NOTE CANNOT BE SPOKEN FOR AN ITEM THAT CARRIES NO KEY. The note's
    #: provenance is the key; without one there is nothing to vouch for it.
    assert l4.words_frame(subject=row["subject"], origin="becoming", why="opening",
                          note="a note from nowhere", store_key="") == before


# ----------------------------------------------------- the reverse-apply arm


def test_REVERSE_APPLY_the_pre_fix_call_puts_the_SLUGGED_KEY_in_the_frame(store):
    """**THE LIVE DEFECT, REPRODUCED**, not a mutant killed.

    The pre-219 `words_frame` took `subject`, `origin` and `why` and nothing
    else, and `perform` forwarded exactly those three. Calling today's
    `words_frame` with exactly those three arguments IS the pre-fix code path,
    byte for byte -- the keyless branch is unchanged by this landing (the arm
    above pins that as byte equality), so this arm runs the old behaviour over
    the fixture the writers built and shows what reached the model.

    What it shows is the live shape: a 26-character string of three
    alphanumeric runs separated by two single spaces, with no dot and no
    hyphen, quoted as "this note of your own". That is the string all 7 post-213
    loom and reverie remarks were handed (`subject_chars=26` on every one).

    **WHAT REDS THIS:** nothing about the fix -- it asserts the OLD behaviour,
    so it reds if `slug` changes or if `loom` stops putting the key in
    `subject`, either of which would mean this landing's premise needs
    re-reading. It is here as the reproduction, and the arm above is the fix.
    """
    _arm(store)
    row, _ = _round_trip(_item(store))
    subject = row["subject"]

    pre_fix = l4.words_frame(subject=subject, origin="loom", why="opening")

    assert subject in pre_fix, (
        "the pre-fix call no longer reproduces the defect; the fixture or "
        "`slug` has moved and the premise must be re-read")
    assert QUESTION not in pre_fix, (
        "the robot's own words were never in the pre-fix frame -- that is the "
        "whole defect")
    assert l4.WANT_FRAME.split("{subject}")[0].strip()[-20:] in pre_fix

    #: THE SHAPE, as character classes. The key is never printed.
    assert len(subject) == 26
    assert subject.count(" ") == 2
    assert subject.count(".") == 0 and subject.count("-") == 0
    assert all(part.isalnum() for part in subject.split(" ")), (
        "the live shape is three alphanumeric runs; the dot and the hyphen that "
        "would make it resolvable are gone, which is why no lookup and no "
        "imported spelling can recover it")

    #: AND THE FIXED PATH OVER THE SAME ROW. One call, one difference: the key
    #: and the note the faculty resolved from it.
    fixed = l4.words_frame(subject=subject, origin="loom", why="opening",
                           note=residents.note_for_key(store, row["store_key"]),
                           store_key=row["store_key"])
    assert QUESTION in fixed and subject not in fixed


def test_no_grammar_matcher_was_added_to_the_frames_refusal():
    """The ruling's own constraint, as a pin: the refusal is structural.

    `words_frame`'s branch must be decidable from presence and emptiness alone.
    Driven by a key that LOOKS like nothing the writer would ever mint: it must
    still take the refusal branch, which a prefix test or a hex grammar would
    get wrong (and a matcher against the SLUGGED subject could not get right at
    all -- the slug loses the dot and the hyphen it would have matched on).

    **WHAT REDS THIS:** any shape test on the key or the subject anywhere on
    this path.
    """
    for odd_key in ("k", "x" * 128, "curiosity.", "not.a.curiosity.at.all", "  s  "):
        assert l4.want_reason(note="", store_key=odd_key) == l4.WANT_UNRESOLVED
        assert l4.NO_WANT_FRAME in l4.words_frame(
            subject="curiosity loom abc123def45", origin="loom", store_key=odd_key)
        assert "the one thing" not in l4.words_frame(
            subject="curiosity loom abc123def45", origin="loom",
            store_key=odd_key).split(l4.NO_WANT_FRAME)[-1].removesuffix(l4.WORDS_FRAME)

    #: AND WHITESPACE IS NOT A KEY, by the same rule a whitespace subject is not
    #: a subject (213's own arm).
    assert l4.want_reason(note="", store_key="   ") == ""
    assert l4.words_frame(subject="a want in words", store_key="   ") == \
        l4.words_frame(subject="a want in words")
