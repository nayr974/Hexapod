"""BRIEF 974: the day's digest keeps its texts whole to a guard (972's rule).

personality.md 7.3. 12-11's digest lost its written day summary (dropped as
"reached its length bound (cut)", so `day_summary` was the counted sentence
alone) and kept an `emotional_texture` that stops mid-line ("... while the
robot felt sad about the audio"). The cause was the schema's bound: the
constrained reply is stopped at `maxLength` (or a few characters short, when
the next word would not fit), and `cited._reached` then dropped the item
whole, or kept one that had stopped short of its bound.

Now the sizes stay what the prompt ASKS for; the schema's bound for each
field is a guard at twice that, and the reply ceiling is measured on it. A
text that reaches the guard is KEPT, cut at its last sentence end (failing
one, at its last whole word with the mark), and counted on the digest row
(`texts_cut`), never dropped for its length and never left mid-word.

Every guard below is written as `2 *` the asked size, so each test fails on
its own assertion against the pre-974 code.
"""

from __future__ import annotations

import datetime as _dt
import json
import sqlite3
from collections.abc import Callable
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import iso, read_state, write_state
from mind.nightly import Digest as Context
from mind.position import REPLY_INDENT, cap_of

from mind import becoming, cited, daynotes, nightly

TZ = ZoneInfo(becoming.DEFAULT_TZ)
LIVE = "reachy"


def empty(**over: Any) -> dict[str, Any]:
    reply: dict[str, Any] = {
        "day_summary": {"text": "", "cites": []}, "events": [], "people": [],
        "emotional_texture": {"text": "", "cites": []}, "themes": [], "reactions": [],
        "questions": [], "intentions": [], "subjects": [], "overheard": []}
    reply.update(over)
    return reply


class Gateway:
    """The nightly gateway handle: every request and its max_tokens kept."""

    def __init__(self, answer: Callable[[], dict[str, Any]]) -> None:
        self.answer = answer
        self.max_tokens: list[int | None] = []

    def complete_json(self, messages, schema, **kw) -> dict[str, Any]:
        self.max_tokens.append(kw.get("max_tokens"))
        return json.loads(json.dumps(self.answer()))


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.delenv(daynotes.MEMORY_DIR_ENV, raising=False)
    with Store.open(tmp_path / "974.db") as handle:
        yield handle


def seeded_day(store) -> tuple[_dt.date, int]:
    """One turn of his, five days back at 09:00 local; the NOTE day is
    derived from that row (`nightly.target_date_for`)."""
    day = (_dt.datetime.now(TZ) - _dt.timedelta(days=5)).date()
    at = _dt.datetime(day.year, day.month, day.day, 9, 0, tzinfo=TZ)
    conn = sqlite3.connect(str(store.path))
    cur = conn.execute(
        "INSERT INTO turns (ts, writer, session_id, role, text, speaker, source,"
        " speech_outcome) VALUES (?,?,?,?,?,?,?,?)",
        (iso(at.timestamp()), "test", LIVE, "user", "The audio dropped again today.",
         "Ryan", "voice", None))
    conn.commit()
    conn.close()
    return nightly.target_date_for(at), int(cur.lastrowid)


def sentences(n: int) -> str:
    """Whole sentences, `n` characters exactly, ending at a full stop."""
    head = ("Ryan talked about the audio and the name. " * 40)[: n - 3]
    head = head[: head.rfind(" ")]
    out = f"{head} {'a' * (n - len(head) - 2)}."
    assert len(out) == n and out.endswith("a.")
    return out


def test_a_summary_at_the_old_bound_keeps_its_summary() -> None:
    """12-11's day summary: a written summary at the schema's old bound
    (`SUMMARY_CHARS`, 400) was dropped whole, leaving the counted line alone.
    At the asked size it is inside the guard and is kept whole, as is a
    texture and a person's note at theirs. MUTATION: restore `_reached` at
    the asked size and all three are dropped."""
    summary = sentences(cited.SUMMARY_CHARS)
    texture = sentences(cited.TEXTURE_CHARS)
    note = sentences(cited.CLAIM_CHARS)
    out = cited.check(empty(
        day_summary={"text": summary, "cites": ["t1"]},
        emotional_texture={"text": texture, "cites": ["t1"]},
        people=[{"name": "Ryan", "note": note, "cites": ["t1"]}]))
    assert out["day_summary"] == summary, out
    assert out["emotional_texture"] == texture, out
    assert out["people"] == [{"name": "Ryan", "note": note}], out["people"]
    assert out["dropped"] == {}, out["dropped"]
    assert out.get("texts_cut", 0) == 0


def test_one_past_the_guard_is_cut_at_a_sentence_end_and_counted(store) -> None:
    """A texture that reached the guard (stopped mid-word, the way the
    bound stops a reply) is kept to its last sentence end inside it; a
    summary with no sentence end at all is kept to its last whole word with
    the mark. Both are counted on the digest row as `texts_cut`; nothing is
    dropped. MUTATION: drop a text that reaches its bound (the pre-974
    `DROP_CUT`) and both fields are empty."""
    day, his = seeded_day(store)
    head = "Ryan was amused by the name correction. He was practical about the briefing."
    guard_texture = 2 * cited.TEXTURE_CHARS
    texture = (head + " Then the robot felt sad about the audio dropping out of the "
               "conversation for a long while again, and again, and once more, while "
               "the music kept playing in the other room through the whole evening")
    texture = texture[:guard_texture]
    assert len(texture) == guard_texture and not texture.endswith(".")
    guard_summary = 2 * cited.SUMMARY_CHARS
    summary = ("a long run of words with no end mark at all " * 40)[:guard_summary]
    assert len(summary) == guard_summary
    gateway = Gateway(lambda: empty(
        day_summary={"text": summary, "cites": [f"t{his}"]},
        emotional_texture={"text": texture, "cites": [f"t{his}"]}))

    out = becoming.nightly(store, Context(target_date=day, data={}, gateway=gateway), day)

    assert out.get("ok") is True, out
    digest = dict(becoming.load_row(store).get("digest") or {})
    assert digest["emotional_texture"] == head, digest["emotional_texture"]
    kept = digest["day_summary"].split(". ", 1)[1]
    assert kept.endswith(cited.CUT_MARK) and len(kept) <= guard_summary, kept
    assert summary.startswith(kept[: -len(cited.CUT_MARK)]), kept
    assert summary[len(kept) - len(cited.CUT_MARK)] == " ", "never mid-word"
    rows = [json.loads(r["json"]) if isinstance(r.get("json"), str) else r.get("json")
            for r in store.query("ledger", where={"source": becoming.LEDGER_SOURCE})]
    row = next(r for r in rows if (r or {}).get("event") == "digest")
    assert row.get("texts_cut") == 2, row
    assert not row.get("dropped"), row


def test_the_schema_bound_is_the_guard_and_the_ceiling_is_measured_on_it(store) -> None:
    """Each field's `maxLength` is twice the asked size; the prompt states
    the asked size; the reply ceiling is the guarded schema's cap, and the
    call is asked at it. MUTATION: leave the schema at the asked sizes and
    the bounds and the ceiling are the old ones (6094)."""
    props = cited.DIGEST_SCHEMA["properties"]
    text = props["day_summary"]["properties"]["text"]["maxLength"]
    assert text == 2 * cited.SUMMARY_CHARS, text
    assert props["emotional_texture"]["properties"]["text"]["maxLength"] == \
        2 * cited.TEXTURE_CHARS
    assert props["events"]["items"]["properties"]["text"]["maxLength"] == 2 * cited.CLAIM_CHARS
    person = props["people"]["items"]["properties"]
    assert person["note"]["maxLength"] == 2 * cited.CLAIM_CHARS
    assert person["name"]["maxLength"] == 2 * cited.NAME_CHARS
    assert props["overheard"]["items"]["properties"]["text"]["maxLength"] == \
        2 * cited.OVERHEARD_CHARS
    rules = " ".join(cited.CITE_RULES)
    assert f"{cited.SUMMARY_CHARS} characters" in rules, rules
    assert f"{cited.TEXTURE_CHARS} characters" in rules, rules
    ceiling = cap_of(cited.DIGEST_SCHEMA, indent=REPLY_INDENT)
    assert becoming.COMPREHEND_CAP == cited.DIGEST_MAX_TOKENS == ceiling
    assert ceiling > 6094, ceiling
    day, his = seeded_day(store)
    gateway = Gateway(lambda: empty(day_summary={"text": "A short day.", "cites": [f"t{his}"]}))
    becoming.nightly(store, Context(target_date=day, data={}, gateway=gateway), day)
    assert gateway.max_tokens == [ceiling], gateway.max_tokens


def test_a_remake_mark_comprehends_its_day_again(store) -> None:
    """The catch-up's route: a stored digest for the day with every faculty
    stamped is SKIPPED by the re-run guard; a `remake` mark naming that day
    (written by `tools/catch_up_974_digest.py --apply`) makes the becoming
    leg comprehend it again, and the fresh digest row carries no mark.
    MUTATION: drop the mark's branch from `resume_plan` and the leg skips."""
    day, his = seeded_day(store)
    names = sorted(becoming.LIVE_SYSTEMS & becoming.IMPLEMENTED)
    write_state(store, becoming.STATE, {
        "date": day.isoformat(), "digest": {"day_summary": "The old one."},
        "integrated": dict.fromkeys(names, "2026-01-01T00:00:00.000Z"),
        "remake": day.isoformat()}, writer=becoming.WRITER)
    assert becoming.resume_plan(store, day)["action"] == "comprehend"
    gateway = Gateway(lambda: empty(day_summary={"text": "The new one.", "cites": [f"t{his}"]}))
    out = becoming.nightly(store, Context(target_date=day, data={}, gateway=gateway), day)
    assert out.get("action") == "comprehend", out
    row = read_state(store, becoming.STATE) or {}
    assert "The new one." in row["digest"]["day_summary"], row
    assert "remake" not in row, row
    #: A mark for ANOTHER day changes nothing (the remake is that day's only).
    write_state(store, becoming.STATE, {**row, "integrated": dict.fromkeys(names, "x"),
                                        "remake": (day - _dt.timedelta(days=1)).isoformat()},
                writer=becoming.WRITER)
    assert becoming.resume_plan(store, day)["action"] == "skip"


def _tool():
    import importlib.util
    import pathlib

    path = pathlib.Path(__file__).resolve().parents[2] / "tools/catch_up_974_digest.py"
    spec = importlib.util.spec_from_file_location("catch_up_974_digest", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_catch_up_keeps_the_old_digest_and_episode_then_marks_the_day(store) -> None:
    """`tools/catch_up_974_digest.py`: the dry read writes nothing; the
    apply keeps the old digest row and the old episode as ledger versions,
    deletes nothing, and marks the row so the leg comprehends the day again;
    a stored digest of another day is refused. MUTATION: write the mark
    without the versions and the old texts are lost."""
    from mind import episodic

    tool = _tool()
    day, _his = seeded_day(store)
    names = sorted(becoming.LIVE_SYSTEMS & becoming.IMPLEMENTED)
    old = {"date": day.isoformat(), "integrated": dict.fromkeys(names, "x"),
           "digest": {"day_summary": "He said 99 things to me today.",
                      "emotional_texture": "Ryan was amused, while the robot felt sad about"}}
    write_state(store, becoming.STATE, old, writer=becoming.WRITER)
    episodic.save(store, {**episodic.empty_state(), "episodes": [
        {"date": day.isoformat(), "summary": "He said 99 things to me today.",
         "texture": old["digest"]["emotional_texture"]}]})

    seen = tool.read(store, day)
    tool.check(seen)
    assert seen["marked"] is False and seen["episode"]["summary"].startswith("He said 99")
    assert read_state(store, becoming.STATE) == old

    out = tool.mark(store, day)
    assert out["marked"] is True, out
    rows = {r["id"]: json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger")}
    assert rows[out["digest_version"]]["row"] == old
    assert rows[out["episode_version"]]["episode"]["texture"] == \
        old["digest"]["emotional_texture"]
    row = read_state(store, becoming.STATE) or {}
    assert {k: v for k, v in row.items() if k != becoming.REMAKE_KEY} == old
    assert becoming.resume_plan(store, day)["action"] == "comprehend"
    assert episodic.episode_for(episodic.load(store), day.isoformat())["summary"]

    lines = tool.env_lines(day, at_min=6)
    assert f"BRAIN_NIGHTLY_ONCE_DATE {day.isoformat()}" in lines[0]
    assert lines[1].endswith("BRAIN_NIGHTLY_ONCE_ONLY becoming+episodic")
    write_state(store, becoming.STATE, {**old, "date": (day + _dt.timedelta(days=1))
                                        .isoformat()}, writer=becoming.WRITER)
    with pytest.raises(SystemExit):
        tool.check(tool.read(store, day))
