"""Becoming's rules: the digest schema, the run order, the resume guard.

`docs/rules/mind-faculties.md` s4 (and `mind/digest.py`, which is s4.3 as a
type). Section references are in each docstring as `[s4.3]`.

The two fixed bugs this file holds the line on:

* **extraction bug 1** (D2, D3): every date is the scheduler's target date.
  `test_every_corpus_section_is_filtered_on_the_target_date` and
  `test_the_mood_offset_is_written_against_the_target_date_not_today` are the
  two that would fail if a `date.today()` came back.
* the empty-corpus and comprehension-failure branches, which are what make a
  "the night ran and wrote nothing" outcome distinguishable from a crash.
"""

from __future__ import annotations

import datetime as _dt
import sqlite3
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import write_state
from mind.digest import Digest
from mind.nightly import Digest as Context

from mind import becoming
from mind import digest as digest_mod
from mind import mood as mood_engine
from mind import taste as taste_engine

TZ = ZoneInfo("America/Vancouver")
DAY = date(2026, 9, 6)


def at(hour: int, minute: int = 0, *, day: date = DAY) -> float:
    return _dt.datetime(day.year, day.month, day.day, hour, minute, tzinfo=TZ).timestamp()


def iso(ts: float) -> str:
    return _dt.datetime.fromtimestamp(ts, _dt.UTC).isoformat(timespec="milliseconds") \
        .replace("+00:00", "Z")


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _write_prompts(root, *, placeholder: bool):
    """A `prompts/` tree: the persona files, marked or not.

    `becoming.PERSONA_MARKER` is the whole difference; everything else about
    the two trees is the same, so a test that swaps one for the other is
    swapping the one thing `persona_note()` reads.
    """
    root.mkdir(parents=True, exist_ok=True)
    for name in becoming.PERSONA_FILES:
        head = f"{becoming.PERSONA_MARKER} Ryan's real file replaces this -->\n" \
            if placeholder else ""
        (root / name).write_text(f"{head}# {name}\nfiller.\n", encoding="utf-8")
    return root


@pytest.fixture()
def placeholder_prompts(tmp_path):
    """A `prompts/` tree whose persona files are placeholders.

    The rule under test ("a faculty run against placeholders says so") is about
    the content of those files, not about this repository -- Ryan's real
    `SOUL.md` and `IDENTITY.md` carry no marker -- so the tests that hold the
    rule read a tree they wrote themselves, through
    `persona_note(prompts_dir=...)`. No patching: the reading stays a reading.
    """
    return _write_prompts(tmp_path / "prompts", placeholder=True)


@pytest.fixture()
def real_prompts(tmp_path):
    """The other half: a `prompts/` tree with no marker, i.e. what ships now."""
    return _write_prompts(tmp_path / "real-prompts", placeholder=False)


@pytest.fixture()
def placeholder_repo(placeholder_prompts, monkeypatch):
    """`placeholder_prompts`, and the repository pointed at it.

    Only for the two tests that go through `becoming.nightly()`, which calls
    `persona_note()` itself with no directory to pass: `_repo_prompts` is the
    single seam that reaches that internal call. Every other test passes
    `prompts_dir=` instead.
    """
    monkeypatch.setattr(becoming, "_repo_prompts", lambda: placeholder_prompts)
    return placeholder_prompts


@pytest.fixture()
def real_repo(real_prompts, monkeypatch):
    """`real_prompts`, and the repository pointed at it -- for `nightly()`."""
    monkeypatch.setattr(becoming, "_repo_prompts", lambda: real_prompts)
    return real_prompts


class Gateway:
    """The pool's gateway handle, stubbed. `mind/nightly.py`'s signature."""

    def __init__(self, *replies: Any) -> None:
        self.replies = list(replies)
        self.calls: list[dict] = []

    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=None, consumer="nightly"):
        self.calls.append({"messages": messages, "schema": schema, "consumer": consumer,
                           "deadline_s": deadline_s, "max_tokens": max_tokens})
        if not self.replies:
            raise RuntimeError("no reply queued")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def add_turn(store, text: str, ts: float, *, role: str = "user", speaker: str = "ryan") -> None:
    """One `turns` row with a chosen `ts`.

    `Store.append` stamps `ts` itself ("written by the store, not the caller"),
    which is right for the contract and useless for a test about *which day* a
    row belongs to, so the fixture writes the row through the same connection
    the store opened.
    """
    conn = sqlite3.connect(str(store.path))
    try:
        conn.execute(
            "INSERT INTO turns (ts, writer, session_id, role, text, speaker)"
            " VALUES (?,?,?,?,?,?)",
            #: BRIEF 853: the live session, the day's conversation.
            (iso(ts), "test", "reachy", role, text, speaker),
        )
        conn.commit()
    finally:
        conn.close()


def ctx(gateway=None, data=None, day: date = DAY) -> Context:
    return Context(target_date=day, data=dict(data or {}), gateway=gateway)


DIGEST = {
    "day_summary": "Ryan worked at the desk most of the afternoon.",
    "events": ["the kettle boiled over", "Ryan fixed the hall light"],
    "people": [{"name": "ryan", "note": "in a good mood about the light"}],
    "emotional_texture": "steady, a little pleased",
    "themes": ["the house", "small repairs"],
    "reactions": ["liked the new lamp"],
    "questions": ["why did the light flicker for a week?"],
    "intentions": ["finish the shelf"],
}


def cited_reply(digest: dict, token: str = "t1") -> dict:
    """BRIEF 952: `digest` as the model now answers it, every item citing
    `token` (the day's first turn, his), with no overheard section."""
    out: dict = {"overheard": [], "subjects": []}
    for key, value in digest.items():
        if isinstance(value, str):
            out[key] = {"text": value, "cites": [token]}
        elif key == "people":
            out[key] = [{**p, "cites": [token]} for p in value]
        else:
            out[key] = [{"text": v, "cites": [token]} for v in value]
    return out


# ------------------------------------------------------------- the schema


def test_the_digest_has_exactly_the_nine_keys():
    """[s4.3] "The model returns bare JSON with exactly these keys"
    (`becoming.py:236-245`, present at import 2026-06-10), plus BRIEF 471's
    ninth, `subjects` (the interest engine's source)."""
    assert digest_mod.SCHEMA_KEYS == (
        "day_summary", "events", "people", "emotional_texture", "themes",
        "reactions", "questions", "intentions", "subjects",
    )
    assert [f.name for f in digest_mod.FIELDS] == list(digest_mod.SCHEMA_KEYS)
    #: BRIEF 952: and the overheard section, its own key beside them.
    assert set(becoming.DIGEST_SCHEMA["properties"]) == {*digest_mod.SCHEMA_KEYS, "overheard"}
    assert becoming.DIGEST_SCHEMA["additionalProperties"] is False


def test_each_field_records_its_type_and_its_consumers():
    """[s4.3] the table's "Type" and "Consumed by" columns, carried as data."""
    by_name = {f.name: f for f in digest_mod.FIELDS}
    #: BRIEF 613: the "1-2" count nothing kept, said as the answer's shape.
    assert by_name["day_summary"].type == "string, a plain sentence or two"
    assert by_name["people"].type == "list of {name, note}"
    assert "mood" in by_name["emotional_texture"].consumed_by
    assert by_name["questions"].consumed_by == ("curiosity",)
    assert by_name["intentions"].consumed_by == ("goals",)


def test_coerce_drops_unknown_keys_and_fills_missing_ones():
    """[s4.3] "exactly these keys": what the model sent is not what is stored."""
    built = Digest.coerce({"day_summary": "a day", "nonsense": 1, "events": "one thing"},
                          date="2026-09-06")
    assert built.day_summary == "a day"
    assert built.events == ["one thing"]          # a string becomes a one-item list
    assert built.people == [] and built.themes == []
    #: BRIEF 952: the checked claims and the overheard section ride beside them.
    assert set(built.to_payload()) == {*digest_mod.SCHEMA_KEYS, "claims", "overheard"}
    assert not built.empty


def test_people_are_coerced_to_name_and_note():
    built = Digest.coerce({"people": [{"name": "ryan", "note": "tired"}, "sam", {"note": "x"}]},
                          date="2026-09-06")
    assert built.people == [{"name": "ryan", "note": "tired"}, {"name": "sam", "note": ""}]
    assert built.names == ["ryan", "sam"]
    assert built.note_for("Ryan") == "tired"


def test_an_empty_digest_is_the_guard_the_resume_rule_reads():
    """[s4.4] "else if the saved digest is a non-empty dict"."""
    assert Digest(date="2026-09-06").empty
    assert not Digest.coerce(DIGEST, date="2026-09-06").empty


def test_of_prefers_the_context_then_the_row_and_never_another_date(store):
    """[D14] "people.py re-reads `state/becoming.json` itself, as does episodic".

    The port passes the digest *and* keeps the read, because a faculty resumed
    on its own has no context to be passed -- but a row for another date is
    not this night's digest.
    """
    built = Digest.coerce(DIGEST, date=DAY.isoformat())
    becoming.save_digest(store, built)
    assert Digest.of(store, ctx(data=DIGEST), DAY).day_summary == DIGEST["day_summary"]
    assert Digest.of(store, ctx(), DAY).day_summary == DIGEST["day_summary"]
    assert Digest.of(store, ctx(), date(2026, 9, 7)).empty
    assert Digest.of(store, None, DAY).day_summary == DIGEST["day_summary"]


def test_the_prompt_carries_every_shaping_rule():
    """[s4.3] the six prompt rules (`becoming.py:250-275`), plus task 20's
    seventh: what the corpus's speech marks mean.

    The count is asserted so that adding a rule is a deliberate act with a test
    change beside it, which is how the seventh arrived.
    """
    #: BRIEF 471 (2): the eighth, what `subjects` holds.
    assert len(digest_mod.PROMPT_RULES) == 8
    messages = becoming.comprehend_messages({}, DAY)
    system = messages[0]["content"]
    for rule in digest_mod.PROMPT_RULES:
        assert rule in system
    assert "never infer a visitor" in system.lower()


def test_the_prompt_says_what_the_speech_marks_mean():
    """[task 20 A.2] "The comprehension prompt gains one sentence saying what
    the marks mean and that the robot's own replies may be the source of a
    day's repetition."

    Task 18's first digest read 2026-09-06 as Ryan repeating himself when it
    was the robot being cut off (results 18, F.8.3). The prompt has to say so,
    or a model reads the marks as noise.
    """
    system = becoming.comprehend_messages({}, DAY)[0]["content"]
    assert "[not spoken:" in system
    assert "[cut off:" in system
    lowered = system.lower()
    assert "never heard" in lowered
    assert "the robot's own replies" in lowered


# --------------------------------------------------------------- the anchor


def test_the_anchor_is_local_noon_of_the_target_date():
    """[s4.1] "REF_EPOCH = local noon of the target date ... Noon-anchored so
    the whole-day arithmetic can't slip across midnight/DST" (2026-06-10)."""
    assert becoming.REF_HOUR == 12
    anchor = becoming.ref_epoch(DAY)
    assert _dt.datetime.fromtimestamp(anchor, TZ).hour == 12
    assert _dt.datetime.fromtimestamp(anchor, TZ).date() == DAY
    start, end = becoming.day_bounds(DAY)
    assert start < anchor < end and (end - start) == 86400.0


def test_every_corpus_section_is_filtered_on_the_target_date(store):
    """[s4.2, D2, D3] "Every corpus filter uses the anchor ... the off-by-one
    that recorded an empty new day". Nothing here reads wall-clock today."""
    other = date(2026, 9, 5)
    for day, text in ((DAY, "today's line"), (other, "yesterday's line")):
        add_turn(store, text, at(14, day=day))
    write_state(store, "mind.mood", {
        "line": "Settled.",
        "recent_nudges": [
            {"at": at(15), "reason": "the light works", "dv": 0.2, "da": 0.0},
            {"at": at(15, day=other), "reason": "old news", "dv": 0.1, "da": 0.0},
        ],
    }, writer="t")
    store.append("ledger", {"source": "perception", "json": {
        "ts": iso(at(13)), "names": ["ryan"], "present": True, "action": "reached_for",
        "target": "mug"}}, writer="t")
    store.append("ledger", {"source": "perception", "json": {
        "ts": iso(at(13, day=other)), "names": ["sam"], "present": True}}, writer="t")
    store.append("ledger", {"source": "integration", "json": {
        "event": "scrobble", "at": iso(at(16)), "title": "Kind of Blue",
        "artist": "Miles Davis"}}, writer="t")

    sections = becoming.gather_corpus(store, DAY)
    assert "today's line" in sections["log"]["today"]
    assert "today's line" not in sections["log"]["yesterday"]
    assert "yesterday's line" in sections["log"]["yesterday"]
    assert [n["reason"] for n in sections["mood"]["nudges"]] == ["the light works"]
    assert sections["present"]["names"] == ["ryan"]
    assert sections["actions"]["counts"] == {"reached_for": 1}
    assert sections["actions"]["noticed"] == ["mug"]
    assert sections["music"] == [{"title": "Kind of Blue", "artist": "Miles Davis"}]


def test_the_music_row_accepts_the_key_the_scrobbler_actually_writes(store):
    """[s20] the daily-digest bug: "filters `music_log.jsonl` rows on `ts`, but
    the scrobbler writes `at`", so its music row is always empty. Becoming's
    reader takes either key, which is that bug fixed on this side of it."""
    store.append("ledger", {"source": "integration", "json": {
        "event": "scrobble", "at": iso(at(9)), "title": "A", "artist": "B"}}, writer="t")
    store.append("ledger", {"source": "integration", "json": {
        "event": "scrobble", "ts": iso(at(10)), "title": "C", "artist": "D"}}, writer="t")
    assert [m["title"] for m in becoming.gather_corpus(store, DAY)["music"]] == ["A", "C"]


def test_no_one_detected_is_an_explicit_line_not_silence(store):
    """[s4.2 §3a] "else an explicit 'no one detected' line"."""
    sections = becoming.gather_corpus(store, DAY)
    assert sections["present"] == {"names": [], "detected": False}
    assert "no one detected" in becoming.render_corpus(sections, DAY)


def test_a_thin_day_writes_no_digest_and_is_not_a_failure(store):
    """[s4.2] "If the corpus is empty the run prints 'thin day' and exits 0"."""
    outcome = becoming.nightly(store, ctx(Gateway()), DAY)
    assert outcome == {"ok": True, "action": "thin day", "why": "the corpus is empty",
                       "date": DAY.isoformat()}
    assert becoming.load_row(store) == {}


def test_the_standing_needs_row_reads_the_chronic_levels(store):
    """[s4.2 §7] "drives.chronic(7) levels ≥ 0.45, labelled Connection/
    Stimulation/Growth" -- "a chronically-unmet need is a real felt state"."""
    for hour in range(0, 24, 2):
        store.append("ledger", {"source": "mood", "json": {
            "event": "mood_history", "ts": iso(at(hour)),
            "drives": {"social": 0.7, "restless": 0.1, "competence": 0.5}}}, writer="t")
    needs = becoming.gather_corpus(store, DAY)["needs"]
    assert any(n.startswith("Connection") for n in needs)
    assert any(n.startswith("Growth") for n in needs)
    assert not any(n.startswith("Stimulation") for n in needs)


# ------------------------------------------------------ order and guards


def test_the_run_order_is_the_eleven_verbatim():
    """[s4.4] `becoming.py:1013`, order as of 2026-06-30."""
    assert becoming.RUN_ORDER == (
        "lived", "mood", "interests", "goals", "curiosity", "relationships",
        "rituals", "intents", "episodic", "concepts", "self_intentions",
    )
    assert becoming.LIVE_SYSTEMS == frozenset(becoming.RUN_ORDER)
    assert len(becoming.RUN_ORDER) == 11
    # lived first, episodic before concepts, self_intentions last.
    order = list(becoming.RUN_ORDER)
    assert order[0] == "lived"
    assert order.index("interests") < order.index("goals")
    assert order.index("relationships") < order.index("rituals")
    assert order.index("episodic") < order.index("concepts")
    assert order[-1] == "self_intentions"


def test_the_faculties_register_with_the_rules_timeout_and_their_deps():
    """[s4.4] the 900 s child cap becomes the per-faculty pool timeout."""
    from mind import faculties as faculty_registry

    registered = {f.name: f for f in faculty_registry.assemble()}
    for name in ("becoming", "mood_integrate", "people", "rituals", "intentions",
                 "episodic", "concepts", "self_intentions"):
        assert registered[name].timeout_s == becoming.FACULTY_TIMEOUT_S == 900.0
        assert registered[name].tier == "a" and registered[name].priority == 2
    assert registered["mood_integrate"].deps == ("becoming",)
    assert registered["episodic"].order > registered["rituals"].order
    assert registered["concepts"].order > registered["episodic"].order
    assert registered["self_intentions"].order == max(
        registered[n].order for n in ("mood_integrate", "people", "rituals",
                                      "intentions", "episodic", "concepts",
                                      "self_intentions"))


def test_the_faculties_this_slice_does_not_have_are_recorded_not_dropped(store):
    """[D1] "a failed dependency means 'run with what exists and record the
    gap'" -- and a faculty that was never built is the same case."""
    missing = set(becoming.RUN_ORDER) - becoming.IMPLEMENTED
    #: `goals` and `curiosity` ARE built and are PEERS at ORDER 46 and 48, not
    #: becoming's own children, so they stay in this set: `IMPLEMENTED` is
    #: "the integrators becoming runs itself", which is what `resume_plan`
    #: reads it as.
    assert missing == {"lived", "interests", "goals", "curiosity"}
    add_turn(store, "hello", at(14))
    becoming.nightly(store, ctx(Gateway(DIGEST)), DAY)
    gaps = becoming.load_row(store)["gaps"]
    assert missing <= set(gaps)
    #: **TASK 324: THE GOALS GAP IS ABOUT THE ROW AND NOT THE ENGINE.** It read
    #: "no goals engine in this slice" for every night since task 18 and the
    #: sentence was true; now the engine exists and this store has no goals row
    #: yet, so the gap says THAT. With a row, there is no `goals` gap at all --
    #: asserted in `tests/rules/test_324_the_robot_has_a_few_goals_of_its_own.py`.
    assert gaps["goals"] == "no goals row yet"


@pytest.mark.parametrize(
    ("saved_date", "saved_digest", "integrated", "action"),
    [
        (None, None, {}, "comprehend"),                       # nothing yet
        ("2026-09-05", DIGEST, {}, "comprehend"),             # another date
        ("2026-09-06", DIGEST, "all", "skip"),                # all stamped
        ("2026-09-06", DIGEST, {"mood": "x"}, "resume"),      # some missing
        ("2026-09-06", {}, {"mood": "x"}, "fail"),            # no saved digest
    ],
)
def test_the_resume_guard_has_four_branches(store, saved_date, saved_digest,
                                            integrated, action):
    """[s4.4, D4] the re-run guard verbatim, and D4's correction.

    "integrations are NOT idempotent (interest deltas re-apply, mood
    re-nudges)" is why `skip` exists at all; D4 is why the comparison is
    against the scheduler's target date rather than a wall-clock yesterday.
    """
    wanted = sorted(becoming.LIVE_SYSTEMS & becoming.IMPLEMENTED)
    if saved_date is not None:
        stamps = dict.fromkeys(wanted, "2026-09-06T03:15:00Z") \
            if integrated == "all" else dict(integrated)
        write_state(store, becoming.STATE, {
            "date": saved_date, "digest": saved_digest, "integrated": stamps,
        }, writer="t")
    assert becoming.resume_plan(store, DAY)["action"] == action


def test_resume_re_runs_the_missing_faculties_without_re_comprehending(store):
    """[s4.4] "re-run only the missing faculties from the saved digest without
    re-comprehending". The 2026-06-11 incident is the reason: "a daemon restart
    at 03:16 killed the pass right after mood, and the date-only guard then
    skipped the day forever; five faculties never consumed the digest"."""
    write_state(store, becoming.STATE, {
        "date": DAY.isoformat(), "digest": DIGEST, "integrated": {"mood": "then"},
    }, writer="t")
    gateway = Gateway()  # any call would raise: none is made
    context = ctx(gateway)
    outcome = becoming.nightly(store, context, DAY)
    assert outcome["action"] == "resume" and gateway.calls == []
    assert context.data["day_summary"] == DIGEST["day_summary"]
    assert "concepts" in outcome["missing"]


def test_a_comprehension_failure_writes_no_digest_and_says_so(store):
    """[s4.4] "Comprehension failure: no digest written, exit 1, nothing
    integrated"."""
    add_turn(store, "hello", at(14))
    outcome = becoming.nightly(store, ctx(Gateway(RuntimeError("tier A is down"))), DAY)
    assert outcome["ok"] is False and "tier A is down" in outcome["error"]
    assert becoming.load_row(store) == {}
    rows = [r["json"] for r in store.query("ledger", where={"source": "becoming"})]
    assert rows[-1]["event"] == "comprehend_failed"


def test_with_no_gateway_the_faculty_records_the_gap_rather_than_raising(store):
    """[D1] the window is worth more than one faculty's model call."""
    add_turn(store, "hi", at(14))
    outcome = becoming.nightly(store, ctx(None), DAY)
    assert outcome["ok"] is False and outcome["error"].startswith("no gateway")


def test_the_digest_row_is_written_before_integration_and_stamped_after(store):
    """[s4.4] "`{date, generated_at, digest}` written before integration", and
    "a LIVE integrator returning 0 writes `integrated[name] = iso()`"."""
    add_turn(store, "hi", at(14))
    #: BRIEF 952r (1): the second read keeps every claim ("all").
    read_all = {"verdicts": [{"n": n, "verdict": "all", "text": ""}
                             for n in range(1, becoming._cited.READ_BATCH + 1)]}
    becoming.nightly(store, ctx(Gateway(cited_reply(DIGEST), read_all, read_all, read_all)),
                     DAY)
    row = becoming.load_row(store)
    assert row["date"] == DAY.isoformat() and row["digest"]["events"] == DIGEST["events"]
    assert row["integrated"] == {}
    becoming.stamp_integrated(store, "mood", becoming.ref_epoch(DAY))
    assert "mood" in becoming.load_row(store)["integrated"]


def test_a_shadow_faculty_applies_nothing():
    """[s4.4] "a faculty not in `LIVE_SYSTEMS` ... prints its plan, applies
    nothing, is not stamped". The gate is retained "so a faculty can be dropped
    back to shadow-print"."""
    assert becoming.shadow("mood") is False
    assert becoming.shadow("mood", live=["rituals"]) is True


def test_the_persona_placeholder_is_named_in_the_digest_and_the_outcome(
        store, placeholder_repo):
    """The brief: "If a faculty needs the persona files ... it runs against the
    placeholder and says so".

    The placeholders are a fixture, not the repository. Ryan's real `SOUL.md`,
    `IDENTITY.md` and `USER.md` landed in `prompts/` on 2026-09-07 and carry no
    marker, so a test that read the repository would assert the rule away the
    moment the rule stopped applying to this tree. The rule is about a faculty
    that *does* run against placeholders, and this fixture is a tree that does.

    The note is read with `prompts_dir=`; `_repo_prompts` is patched only
    because `nightly()` calls `persona_note()` internally with no directory of
    its own to be given.
    """
    note = becoming.persona_note(prompts_dir=placeholder_repo)
    assert "placeholder" in note and "SOUL.md" in note and "IDENTITY.md" in note
    add_turn(store, "hi", at(14))
    outcome = becoming.nightly(store, ctx(Gateway(DIGEST)), DAY)
    assert outcome["persona"] == note
    assert becoming.load_row(store)["persona"] == note


def test_the_persona_note_is_empty_when_the_files_are_real(real_prompts):
    """The other half, and the state that ships: unmarked files, empty note."""
    assert becoming.persona_note(prompts_dir=real_prompts) == ""
    assert becoming.persona_note(real_prompts) == ""      # positional, as before


def test_real_persona_files_leave_the_digest_and_the_prompt_without_a_note(
        store, real_repo):
    """The other half of the rule, through the faculty.

    Ryan's files landed on 2026-09-07, so this is the shipping path: the note
    is "", nothing about a placeholder rides the comprehension prompt, and the
    `state.mind.becoming` row carries an empty `persona` -- which is also why
    `BECOMING.md` prints no `- persona:` line (`brain/context/views.py`).
    """
    assert becoming.persona_note() == ""                  # via the patched repo
    add_turn(store, "hi", at(14))
    gateway = Gateway(DIGEST)
    outcome = becoming.nightly(store, ctx(gateway), DAY)
    assert outcome["ok"] is True and outcome["action"] == "comprehend"
    assert outcome["persona"] == ""
    assert becoming.load_row(store)["persona"] == ""
    system = gateway.calls[0]["messages"][0]["content"]
    assert "placeholder" not in system and "SOUL.md" not in system


def test_the_repository_persona_note_agrees_with_the_repository_files():
    """The note is a reading of `prompts/`, not a constant: marker present in
    the files the brain actually loads <=> note non-empty, naming each file that
    carries one. True while the tree held placeholders and true after Ryan's
    files replaced them (2026-09-07), which is the only form of this assertion
    that survives the swap."""
    root = becoming._repo_prompts()
    assert root is not None, "the repository has a prompts/ directory"
    marked = [name for name in becoming.PERSONA_FILES
              if becoming.PERSONA_MARKER in (root / name).read_text(encoding="utf-8")]
    note = becoming.persona_note()
    assert bool(marked) == bool(note)
    for name in marked:
        assert name in note


# ---------------------------------------------------------- integrators


def test_the_mood_offset_is_written_against_the_target_date_not_today(store):
    """[s4.5, mood] one call, then `mood.apply_day_offset`, clamped by the
    engine's own ranges (`mood.py:42-44,1084-1103`)."""
    gateway = Gateway({"day_offset_v": -0.9, "day_offset_a": 0.5, "why": "a long day"})
    outcome = becoming.nightly_mood(store, ctx(gateway, DIGEST), DAY)
    assert outcome["ok"] is True
    state = store.get("state", "mind.mood")["json"]
    assert state["day_offset_v"] == mood_engine.DAY_OFFSET_V_RANGE[0] == -0.20
    assert state["day_offset_a"] == mood_engine.DAY_OFFSET_A_RANGE[1] == 0.12
    assert state["day_offset_at"] == becoming.ref_epoch(DAY)
    assert "mood" in becoming.load_row(store)["integrated"]
    # Task 20 D.1: sized from this call's own input, floored at the rules' 90 s.
    assert gateway.calls[0]["deadline_s"] >= becoming.MODEL_TIMEOUT_S == 90.0


def test_the_mood_integrator_is_skipped_without_a_texture_or_a_summary(store):
    """[s4.5, mood] "skipped if neither texture nor summary"."""
    gateway = Gateway()
    outcome = becoming.nightly_mood(store, ctx(gateway, {"events": ["x"]}), DAY)
    assert outcome == {"ok": True, "skipped": "no texture and no summary"}
    assert gateway.calls == []


def test_concepts_decay_on_the_target_date_and_the_minting_gap_is_recorded(store):
    """[s4.5, concepts] the deterministic half: "every night (live only):
    `taste.decay_and_prune_concepts(today)`". The clustering half needs the
    moments store, which no part of task 18 owns."""
    state = taste_engine.load(store)
    taste_engine.note_concept(state, "quiet-evening", now_date="2026-01-01", felt=0.4,
                              moment_id="m1")
    row = state["targets"]["concept::quiet evening"]
    row["last_decay"] = "2026-01-01"
    row["last_receipt"] = "2026-01-01"
    taste_engine.save(store, state)

    outcome = becoming.nightly_concepts(store, ctx(), DAY)
    assert outcome["ok"] is True and "no moments store" in outcome["gap"]
    after = taste_engine.load(store)["targets"]
    assert after == {} or abs(after["concept::quiet evening"]["charge"]) < 0.4
    assert becoming.load_row(store)["gaps"]["concepts"] == outcome["gap"]
    assert "concepts" in becoming.load_row(store)["integrated"]


# --------------------------------------------------- becoming's two deps


def test_becomings_two_dependencies_are_registered_faculties():
    """[s1.2, D1] becoming waits on opinions and daily-digest. D1 replaces the
    `after:` guard's "skipped, do not run" with "run with what exists and record
    the gap", which only means anything if the dependency exists."""
    from mind import faculties as faculty_registry

    registered = {f.name: f for f in faculty_registry.assemble()}
    assert registered["becoming"].deps == ("opinions", "daily_digest")
    assert registered["daily_digest"].order < registered["opinions"].order \
        < registered["becoming"].order
    assert registered["opinions"].deps == () and registered["daily_digest"].deps == ()


def test_the_daily_digest_writes_the_grounded_rows_for_the_target_date(store):
    """[s20] the five rows, "the personality passes distill from actual life
    instead of the dream prose" (G2)."""
    add_turn(store, "hello", at(14))
    store.append("ledger", {"source": "perception", "json": {
        "ts": iso(at(13)), "names": ["ryan"], "present": True}}, writer="t")
    store.append("ledger", {"source": "integration", "json": {
        "event": "scrobble", "at": iso(at(16)), "title": "Blue in Green",
        "artist": "Miles Davis"}}, writer="t")
    write_state(store, "mind.mood", {"recent_nudges": [
        {"at": at(15), "reason": "the light works", "dv": 0.2, "da": 0.0}]}, writer="t")
    store.set("entities", "object:mug", {"kind": "object", "label": "a blue mug",
                                         "last_seen": iso(at(12))}, writer="t")
    #: BRIEF 415: an object is in the row because it was SIGHTED that day
    store.append("ledger", {"source": "perception", "json": {
        "event": "object.enter", "key": "object:mug", "label": "a blue mug",
        "at": iso(at(12))}}, writer="t")

    outcome = becoming.nightly_daily_digest(store, ctx(), DAY)
    row = store.get("state", becoming.DAILY_DIGEST_STATE)["json"]
    assert outcome["quiet"] is False and row["date"] == DAY.isoformat()
    assert row["rows"]["around"] == ["ryan"]
    assert row["rows"]["music"] == ["Blue in Green — Miles Davis"]
    assert row["rows"]["mood"] == ["the light works"]
    assert row["rows"]["objects"] == ["a blue mug (from 12:00)"]  # BRIEF 419: its span
    assert row["line"] == ""


def test_the_daily_digest_says_quiet_day_when_there_is_nothing(store):
    """[s20] ""quiet day" line if none"."""
    outcome = becoming.nightly_daily_digest(store, ctx(), DAY)
    assert outcome["quiet"] is True
    assert store.get("state", becoming.DAILY_DIGEST_STATE)["json"]["line"] == "A quiet day."


def test_the_daily_digest_music_row_is_not_empty_this_time(store):
    """[s20] the recorded bug: "filters `music_log.jsonl` rows on `ts`, but the
    scrobbler writes `at`; the Music row is always empty". Fixed, not carried
    (`REWRITE-PLAN.md` 6.4, "Two bugs the plan did not list")."""
    store.append("ledger", {"source": "integration", "json": {
        "event": "scrobble", "at": iso(at(16)), "title": "A", "artist": "B"}}, writer="t")
    outcome = becoming.nightly_daily_digest(store, ctx(), DAY)
    assert outcome["counts"]["music"] == 1


def test_opinions_grow_by_the_step_and_never_more_than_the_cap():
    """[s14] `opinions.py:46-47`: same sign grows by ≥0.15 or to the stated
    value and never more than +0.3 per event; the opposite sign revises."""
    state: dict = {}
    becoming.opinion_add(state, "the blue mug", kind="opinion", subject="reachy",
                         stance=0.2, date=DAY.isoformat())
    assert state["opinions"]["the blue mug"]["stance"] == 0.2
    becoming.opinion_add(state, "the blue mug", kind="opinion", subject="reachy",
                         stance=0.1, date=DAY.isoformat())
    assert state["opinions"]["the blue mug"]["stance"] == pytest.approx(0.35)
    becoming.opinion_add(state, "the blue mug", kind="opinion", subject="reachy",
                         stance=0.95, date=DAY.isoformat())
    assert state["opinions"]["the blue mug"]["stance"] == pytest.approx(0.65)  # +0.3 cap
    becoming.opinion_add(state, "the blue mug", kind="opinion", subject="reachy",
                         stance=-0.4, date=DAY.isoformat(), summary="")
    assert state["opinions"]["the blue mug"]["stance"] == -0.4
    assert state["opinions"]["the blue mug"]["summary"] == ""


def test_opinions_archive_when_stale_and_promote_to_taste_once(store):
    """[s14] "untouched >180 d → archived ... archive cap 200" and the taste
    promotion, with its guard: "must NOT re-note nightly, that would ratchet
    conf toward 1.0" (2026-06-22)."""
    state: dict = {"opinions": {}, "archived": []}
    becoming.opinion_add(state, "loud rooms", kind="opinion", subject="reachy",
                         stance=-0.8, date="2026-01-01", ref="turn-1")
    becoming.opinion_add(state, "the shelf", kind="opinion", subject="reachy",
                         stance=0.9, date=DAY.isoformat(), ref="turn-2")
    write_state(store, becoming.OPINIONS_STATE, state, writer="t")

    first = becoming.nightly_opinions(store, ctx(), DAY)
    assert first["archived"] == ["loud rooms"]           # 248 days untouched
    assert first["promoted"] == ["the shelf"]
    assert taste_engine.load(store)["targets"]["the shelf"]["charge"] > 0
    conf = taste_engine.load(store)["targets"]["the shelf"]["conf"]

    second = becoming.nightly_opinions(store, ctx(), DAY)
    assert second["promoted"] == []                      # the re-note guard
    assert taste_engine.load(store)["targets"]["the shelf"]["conf"] == conf
    #: BRIEF 653: the gap names only what is unported; the engine runs.
    assert "USER.md" in second["gap"] and "interests engine" not in second["gap"]


# ------------------------------------------------------ the rendered views


def test_the_five_mind_views_render_from_the_state_rows(
        store, tmp_path, placeholder_prompts):
    """`docs/contracts/store.md`, Scope and rule 4: the markdown surfaces are
    "rendered views written by the brain from these tables ... never read back
    as sources of truth", regenerated "on the writes that change them".

    One file per faculty whose row is a page a person would read. The renderers
    take the row's payload, so `brain/context/views.py` imports nothing from
    `mind`: a faculty that has not run yet renders as "no row yet".
    """
    from brain.context.views import MIND_VIEWS, RenderedViews

    from mind import episodic, intentions, people, rituals

    views = RenderedViews.for_store(store, tmp_path / "views", debounce_s=0.0)
    views.register()
    assert [name for name, _, _ in MIND_VIEWS] == [
        "BECOMING.md", "PEOPLE.md", "RITUALS.md", "STORY.md", "INTENTIONS.md"]

    # every view exists before any engine has run, and says which row is missing
    views.render_all()
    for filename, key, _ in MIND_VIEWS:
        text = (tmp_path / "views" / filename).read_text(encoding="utf-8")
        assert f"No `state.{key}` row has been written yet." in text or key == \
            "mind.intentions"
    assert views.failures == 0

    day = DAY.isoformat()
    # The persona line is read from a placeholder tree this test wrote, not
    # from the repository: Ryan's real files carry no marker, so a repository
    # reading would render no line and assert nothing (see the pair below).
    persona = becoming.persona_note(prompts_dir=placeholder_prompts)
    becoming.save_digest(store, Digest.coerce(DIGEST, date=day, generated_at=1.0,
                                              persona=persona),
                         integrated={"mood": "then"}, gaps={"lived": "no engine"})
    rituals.save(store, rituals.empty_state(date=day))
    state = episodic.empty_state()
    state["episodes"] = [{"date": day, "summary": "quiet", "beats": ["a beat"],
                          "who": ["ryan"], "salience": 0.8}]
    state["lately_line"] = "working through the port"
    episodic.save(store, state)
    people.save(store, {"version": 2, "forgotten": [],
                        "people": {"ryan": people.new_record("ryan", date=day)}})
    intentions.add(store, intentions.new_intention("water the plants", date=day, now=1.0))
    write_state(store, intentions.DURABLE_STATE, {"intents": [
        {"id": "d1", "speaker": "ryan", "intent": "fix the shelf", "status": "open",
         "when_hint": "this week", "date": day}]}, writer="t")

    written = views.render_all()
    for filename, _, _ in MIND_VIEWS:
        assert filename in written
    becoming_md = (tmp_path / "views" / "BECOMING.md").read_text(encoding="utf-8")
    assert DIGEST["day_summary"] in becoming_md
    assert f"- persona: {persona}" in becoming_md and "placeholder" in becoming_md
    assert "- mood: then" in becoming_md and "- lived: no engine" in becoming_md
    story_md = (tmp_path / "views" / "STORY.md").read_text(encoding="utf-8")
    assert "working through the port" in story_md and "⭐" in story_md
    rituals_md = (tmp_path / "views" / "RITUALS.md").read_text(encoding="utf-8")
    assert "morning-greeting" in rituals_md and "Confirmed (2)" in rituals_md
    people_md = (tmp_path / "views" / "PEOPLE.md").read_text(encoding="utf-8")
    assert "status: primary" in people_md
    intentions_md = (tmp_path / "views" / "INTENTIONS.md").read_text(encoding="utf-8")
    assert "water the plants" in intentions_md and "fix the shelf" in intentions_md
    assert views.failures == 0


def test_the_becoming_view_carries_no_persona_note_when_the_files_are_real(
        store, tmp_path, real_prompts):
    """The other half of the view, and the state that ships since 2026-09-07.

    `persona_note()` on unmarked files is "", `Digest` carries it as "", and
    `brain/context/views.py` prints the `- persona:` line only for a truthy
    persona -- so `BECOMING.md` says nothing about a placeholder. The digest is
    otherwise the one the pair above renders.
    """
    from brain.context.views import RenderedViews

    persona = becoming.persona_note(prompts_dir=real_prompts)
    assert persona == ""
    day = DAY.isoformat()
    becoming.save_digest(store, Digest.coerce(DIGEST, date=day, generated_at=1.0,
                                              persona=persona),
                         integrated={"mood": "then"}, gaps={"lived": "no engine"})
    views = RenderedViews.for_store(store, tmp_path / "views", debounce_s=0.0)
    assert "BECOMING.md" in views.render_all()
    becoming_md = (tmp_path / "views" / "BECOMING.md").read_text(encoding="utf-8")
    assert DIGEST["day_summary"] in becoming_md              # the view rendered
    assert "- persona:" not in becoming_md and "placeholder" not in becoming_md
    assert "- mood: then" in becoming_md
    assert views.failures == 0


def test_a_broken_mind_view_costs_its_own_file_and_no_other(store, tmp_path, monkeypatch):
    """Contract rule 4: "a render failure is logged and never blocks a write" --
    per view, so one unrenderable row does not cost the other four."""
    from brain.context import views as views_mod

    views = views_mod.RenderedViews.for_store(store, tmp_path / "views", debounce_s=0.0)
    monkeypatch.setitem(views_mod._MIND_RENDERERS, "story",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    written = views.render_all()
    assert "STORY.md" not in written and "BECOMING.md" in written
    assert views.failures == 1
    assert (tmp_path / "views" / "SELF.md").is_file()


# ----------------------------- F3: the comprehension's deadline, and its path
#
# Task 18 Part F, finding F3, and the ruling of 2026-09-07: "size becoming's
# deadline from its input the way the summariser's is, stream it so the
# exempt-past-prefill rule applies ... Do not shrink the corpus and do not
# change the prompt; the persona placeholder rides as before."
#
# The measurement behind it, from the night of 2026-09-06
# (`docs/results/18-mind-slice-2.md` F.3): ~34 s of prefill and ~10 tokens/s of
# decode, so the rules' 90 s constant bought roughly 560 of the digest's 1,600
# allowed tokens and the night has no digest.


class StreamingGateway(Gateway):
    """A gateway with both paths, recording which one the faculty asked for."""

    def __init__(self, *replies: Any) -> None:
        super().__init__(*replies)
        self.streamed: list[dict] = []

    def stream_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                    deadline_s=None, consumer="nightly"):
        self.streamed.append({"consumer": consumer, "deadline_s": deadline_s,
                              "max_tokens": max_tokens})
        return self.complete_json(messages, schema, schema_name=schema_name,
                                  max_tokens=max_tokens, deadline_s=deadline_s,
                                  consumer=consumer)


def test_the_comprehension_deadline_is_sized_from_its_own_corpus():
    """[F3] floor + per input token + per output token -- the shape task 14
    Part D.10 gave the history summariser (`summary_deadline_s`), with this
    box's own two rates."""
    messages = [{"role": "system", "content": "a b c"},   # 3 words
                {"role": "user", "content": " ".join(["w"] * 747)}]
    tokens = becoming.approx_tokens("a b c\n" + " ".join(["w"] * 747))
    assert tokens == 1000                                  # 750 words / 0.75
    expected = (becoming.COMPREHEND_FLOOR_S
                + 1000 * becoming.COMPREHEND_S_PER_INPUT_TOKEN
                + becoming.COMPREHEND_MAX_TOKENS * becoming.COMPREHEND_S_PER_OUTPUT_TOKEN)
    assert becoming.comprehend_deadline_s(messages) == round(expected, 1) == 298.6
    # The floor is the rules' own 90 s, so the deadline can only ever be longer
    # than the number s4 records, never shorter.
    assert becoming.COMPREHEND_FLOOR_S == becoming.MODEL_TIMEOUT_S == 90.0
    assert becoming.comprehend_deadline_s([], 0) == 90.0
    # The two rates are the summariser's, cited rather than re-measured.
    from brain.context.history import (
        SUMMARY_S_PER_INPUT_TOKEN,
        SUMMARY_S_PER_OUTPUT_TOKEN,
    )
    assert becoming.COMPREHEND_S_PER_INPUT_TOKEN == SUMMARY_S_PER_INPUT_TOKEN
    assert becoming.COMPREHEND_S_PER_OUTPUT_TOKEN == SUMMARY_S_PER_OUTPUT_TOKEN


def test_every_term_of_the_deadline_is_a_knob(monkeypatch):
    """[F3] "every term is a knob and every default is a measurement"."""
    assert [name for name, _ in becoming.DEADLINE_ENV] == [
        "BRAIN_BECOMING_DEADLINE_FLOOR_S", "BRAIN_BECOMING_S_PER_INPUT_TOKEN",
        "BRAIN_BECOMING_S_PER_OUTPUT_TOKEN"]
    monkeypatch.setenv("BRAIN_BECOMING_DEADLINE_FLOOR_S", "10")
    monkeypatch.setenv("BRAIN_BECOMING_S_PER_INPUT_TOKEN", "0")
    monkeypatch.setenv("BRAIN_BECOMING_S_PER_OUTPUT_TOKEN", "0.01")
    assert becoming.comprehend_deadline_s([{"role": "user", "content": "x"}], 100) == 11.0
    # An unparseable knob is a warning and the default, never a failed night.
    monkeypatch.setenv("BRAIN_BECOMING_S_PER_OUTPUT_TOKEN", "soon")
    assert becoming.comprehend_deadline_s([], 100) == round(
        10.0 + 100 * becoming.COMPREHEND_S_PER_OUTPUT_TOKEN, 1)


def test_the_deadline_always_leaves_the_faculty_cap_a_margin():
    """[F3] the faculty's `timeout_s` is a *kill* and the deadline is a
    give-up: if the deadline could reach the cap, a slow night would be
    recorded as a killed faculty and F2's outcome record -- the whole point of
    the fix beside this one -- would never be written."""
    # s4.2's own caps bound the real corpus: the day's log at 200,000
    # characters plus yesterday's 8,000 and the seven small sections is about
    # 45,000 tokens by the word budget, which sizes to ~325 s.
    at_the_caps = becoming.comprehend_deadline_s("w " * int(220_000 * 0.75 / 4))
    assert 200.0 < at_the_caps < 400.0
    # And nothing sizes past the clamp, whatever it is handed.
    deadline = becoming.comprehend_deadline_s("w " * 400_000, 100_000)
    assert deadline == becoming.FACULTY_TIMEOUT_S - becoming.COMPREHEND_CAP_MARGIN_S == 780.0
    registered = {f.name: f for f in _registered()}
    assert registered["becoming"].timeout_s >= deadline + becoming.COMPREHEND_CAP_MARGIN_S
    assert registered["becoming"].timeout_s == becoming.FACULTY_TIMEOUT_S == 900.0


def _registered() -> list:
    from mind.nightly import FACULTIES

    saved = list(FACULTIES)
    FACULTIES.clear()
    try:
        becoming.register_faculties()
        return list(FACULTIES)
    finally:
        FACULTIES.clear()
        FACULTIES.extend(saved)


def test_the_comprehension_streams_and_carries_the_deadline_it_computed(
        store, placeholder_repo):
    """[F3] "stream it so the exempt-past-prefill rule applies".

    Only a streaming call can be flagged past its prefill: the gateway sets the
    flag on the first delta (`ModelGateway.stream_turn`), and `abort_ambient`
    leaves a flagged call that asked for the exemption alone. On the night, a
    `complete_json` that had been decoding for 50 s still reported
    `past_prefill: false` at `age_s 87.7`.
    """
    add_turn(store, "a long day at the desk", at(14))
    gateway = StreamingGateway(DIGEST)
    outcome = becoming.nightly(store, ctx(gateway), DAY)

    assert outcome["ok"] is True and outcome["action"] == "comprehend"
    assert [c["consumer"] for c in gateway.streamed] == ["becoming.comprehend"]
    assert [c["consumer"] for c in gateway.calls] == ["becoming.comprehend"]
    sent = gateway.calls[0]
    # The deadline on the wire is the one sized from the messages that went
    # with it, and it is longer than the constant the night ran on.
    #: BRIEF 952: the budget is the bounded schema's cap, the deadline from it.
    assert sent["deadline_s"] == becoming.comprehend_deadline_s(sent["messages"],
                                                                becoming.COMPREHEND_CAP)
    assert sent["deadline_s"] > becoming.MODEL_TIMEOUT_S
    assert sent["max_tokens"] == becoming.COMPREHEND_CAP
    assert outcome["deadline_s"] == sent["deadline_s"]
    # The corpus and the prompt are untouched: the ruling forbids both, and the
    # persona placeholder rides as before.
    note = becoming.persona_note(prompts_dir=placeholder_repo)
    assert sent["messages"] == becoming.comprehend_messages(
        becoming.gather_corpus(store, DAY), DAY, note)
    # Pinned to the fixture's note, not the repository's: an empty note is `in`
    # every string, so only a tree that *is* placeholders tests the ride.
    assert note and note in sent["messages"][0]["content"]


def test_a_gateway_without_the_streaming_path_still_comprehends(store):
    """[F3] the fallback: a night that comprehends without the exemption beats
    a night that does not comprehend."""
    add_turn(store, "hello", at(14))
    gateway = Gateway(DIGEST)                       # `complete_json` only
    assert not hasattr(gateway, "stream_json")
    outcome = becoming.nightly(store, ctx(gateway), DAY)
    assert outcome["ok"] is True
    assert gateway.calls[0]["deadline_s"] == outcome["deadline_s"]


def test_a_comprehension_that_runs_out_of_its_deadline_records_it(store):
    """[F2 + F3] the night of 2026-09-06, as the code now records it: the
    outcome carries the error *and* the deadline it was given."""
    add_turn(store, "hello", at(14))
    gateway = StreamingGateway(RuntimeError("DeadlineExceeded: tier a"))
    outcome = becoming.nightly(store, ctx(gateway), DAY)
    assert outcome["ok"] is False and "DeadlineExceeded" in outcome["error"]
    assert outcome["deadline_s"] > becoming.MODEL_TIMEOUT_S
    row = [r["json"] for r in store.query("ledger", where={"source": "becoming"})][-1]
    assert row["event"] == "comprehend_failed" and row["deadline_s"] == outcome["deadline_s"]


def test_the_integration_prompts_are_sized_from_their_own_input(store):
    """[task 20 D.1] "Size each from its input with the F.8.7 formula."

    THIS TEST ASSERTED THE OPPOSITE UNTIL TASK 20, and the change is the point.
    Task 18 F3 sized only becoming's comprehension and left the eight
    integration prompts on s4's flat 90 s, reasoning that they are "a digest in
    and 400 tokens out". F.8.5 then measured one of them: `episodic.curate`
    spent 49.9 s of its 90 on the first real digest -- 55 % of a deadline that
    was supposed to be generous for a small call.

    The rules' number is not lowered and is not replaced. It becomes the FLOOR
    of `sized_deadline_s`, so every one of these calls can only ever get a
    longer deadline than s4 gives it, never a shorter one. That is the same
    property that made F3 safe to apply, and it is why this needs no new rule.
    """
    gateway = Gateway({"day_offset_v": -0.1, "day_offset_a": 0.0, "why": "quiet"})
    becoming.nightly_mood(store, ctx(gateway, DIGEST), DAY)
    sent = gateway.calls[0]
    assert sent["max_tokens"] == becoming.INTEGRATE_MAX_TOKENS == 400
    # The floor is the rules' 90 s and the deadline is above it, never below.
    assert sent["deadline_s"] >= becoming.MODEL_TIMEOUT_S == 90.0
    assert sent["deadline_s"] == becoming.sized_deadline_s(
        sent["messages"], becoming.INTEGRATE_MAX_TOKENS, floor=becoming.MODEL_TIMEOUT_S)
