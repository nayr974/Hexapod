"""BRIEF 952 (decision 375: what was not said to it is not its conversation),
as 952c lands it: only the parts that held in both remakes.

(1) overheard talk goes to the summariser in its own block and comes back in
    its own section, never among what was said of him;
(2) the count line, made by code;
(3) one final join over a split day's parts, so two parts cannot contradict;
(4) no cut-off text stored: a text that reaches its bound is dropped;
(5) the card writer's rows carry speaker and local time, its instruction
    says what "heard" means, a summary frames and is never a citable source;
(6) the summariser's turn rows carry the speaker resolved once and the
    local time rendered once.
Cites are data: nothing is dropped for one, missing or not.

THE DOUBLE IS THE GATEWAY HANDLE the nightly context carries (`complete_json`),
answering in the digest's schema with the tokens of the rows the test seeded.
The day is derived from the rows (`nightly.target_date_for`); nothing reaches
a live store.
"""

from __future__ import annotations

import datetime as _dt
import json
import re
import sqlite3
from collections.abc import Callable
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import iso
from mind.nightly import Digest as Context

from mind import becoming, daynotes, nightly

TZ = ZoneInfo(becoming.DEFAULT_TZ)
LIVE = "reachy"
TOKEN = re.compile(r"\[(t\d+)\]")


def empty(**over: Any) -> dict[str, Any]:
    reply: dict[str, Any] = {
        "day_summary": {"text": "", "cites": []}, "events": [], "people": [],
        "emotional_texture": {"text": "", "cites": []}, "themes": [], "reactions": [],
        "questions": [], "intentions": [], "subjects": [], "overheard": []}
    reply.update(over)
    return reply


class Gateway:
    """The nightly gateway handle: every request kept, each answered by `answer`."""

    def __init__(self, answer: Callable[[list[dict[str, Any]], int], dict[str, Any]]) -> None:
        self.answer = answer
        self.sent: list[list[dict[str, Any]]] = []

    def complete_json(self, messages, schema, **kw) -> dict[str, Any]:
        self.sent.append([dict(m) for m in messages])
        return json.loads(json.dumps(self.answer(self.sent[-1], len(self.sent) - 1)))

    def user(self, i: int) -> str:
        return "\n".join(str(m.get("content") or "") for m in self.sent[i]
                         if m.get("role") == "user")

    def system(self, i: int) -> str:
        return "\n".join(str(m.get("content") or "") for m in self.sent[i]
                         if m.get("role") == "system")


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.delenv(daynotes.MEMORY_DIR_ENV, raising=False)
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def morning() -> _dt.datetime:
    day = (_dt.datetime.now(TZ) - _dt.timedelta(days=5)).date()
    return _dt.datetime(day.year, day.month, day.day, 9, 0, tzinfo=TZ)


class Seeder:
    def __init__(self, store) -> None:
        self.conn = sqlite3.connect(str(store.path))
        self.at = morning()
        self.first: _dt.datetime | None = None

    def turn(self, *, role: str, text: str, source: str | None = None,
             speaker: str | None = None, step_s: float = 60.0) -> int:
        self.first = self.first or self.at
        cur = self.conn.execute(
            "INSERT INTO turns (ts, writer, session_id, role, text, speaker, source,"
            " speech_outcome) VALUES (?,?,?,?,?,?,?,?)",
            (iso(self.at.timestamp()), "test", LIVE, role, text, speaker, source,
             "spoken" if role == "assistant" else None))
        self.at += _dt.timedelta(seconds=step_s)
        return int(cur.lastrowid)

    def gap(self, minutes: int) -> None:
        self.at += _dt.timedelta(minutes=minutes)

    def done(self) -> _dt.date:
        self.conn.commit()
        self.conn.close()
        assert self.first is not None
        return nightly.target_date_for(self.first)


def run(store, day: _dt.date, gateway: Gateway) -> dict[str, Any]:
    out = becoming.nightly(store, Context(target_date=day, data={}, gateway=gateway), day)
    assert out.get("ok") is True, out
    return dict(becoming.load_row(store).get("digest") or {})


def comprehend(store, day: _dt.date, gateway: Gateway, **kw: Any):
    sections = becoming.gather_corpus(store, day)
    return becoming.comprehend(Context(target_date=day, data={}, gateway=gateway),
                               sections, day, **kw)


def told(digest: dict[str, Any]) -> str:
    """Everything the digest says outside its overheard section."""
    parts = [str(digest.get("day_summary") or ""), str(digest.get("emotional_texture") or "")]
    for key in ("events", "themes", "reactions", "questions", "intentions", "subjects"):
        parts += [str(x) for x in digest.get(key) or ()]
    parts += [f"{p.get('name')} {p.get('note')}" for p in digest.get("people") or ()]
    return " | ".join(parts)


def section(user: str, head: str) -> str:
    return user.split(head, 1)[1].split("\n## ", 1)[0] if head in user else ""


# ------------------------------------------------ (1) overheard kept apart


def test_overheard_talk_is_its_own_block_and_comes_back_in_its_own_section(store) -> None:
    from mind.digest import Digest

    from mind import episodic

    seed = Seeder(store)
    hello = seed.turn(role="user", source="voice", speaker="Ryan", text="Morning, Reachy.")
    seed.turn(role="assistant", text="Good morning.")
    heard = seed.turn(role="user", source="overheard", speaker="Ryan",
                      text="I think I'm going to quit my job at the end of the month.")
    day = seed.done()
    gateway = Gateway(lambda _m, _i: empty(
        day_summary={"text": "He said good morning.", "cites": [f"t{hello}"]},
        overheard=[{"text": "Talk in the room about quitting a job.",
                    "cites": [f"t{heard}"]}]))
    digest = run(store, day, gateway)
    user = gateway.user(0)
    #: The summariser is shown the room's talk in its own block, never in the day's talk.
    assert "quit my job" not in section(user, "## Today, whole"), user
    assert f"[t{heard}]" in section(user, "## Overheard in the room") and \
        "quit my job" in section(user, "## Overheard in the room"), user
    assert "Lines under 'Overheard in the room' were not said to you" in gateway.system(0)
    #: And it comes back in its own section, never among what is told.
    assert "quit" not in told(digest), told(digest)
    assert [o["text"] for o in digest["overheard"]] == ["Talk in the room about quitting a job."]
    text = episodic.digest_text(Digest.coerce(digest, date=day.isoformat()), beats=[])
    assert text.splitlines()[-1] == ("Overheard in the room, not said to me: "
                                     "Talk in the room about quitting a job."), text


# ------------------------------------------------ (2) the count line, by code


def test_the_count_line_is_made_by_code(store) -> None:
    seed = Seeder(store)
    seed.turn(role="user", source="voice", speaker="Ryan", text="Morning.")
    seed.turn(role="assistant", text="Good morning.")
    seed.turn(role="user", source="web", text="Typed hello.")
    seed.turn(role="user", source="overheard", speaker="speaker_2", text="Pass the salt.")
    seed.turn(role="user", source="overheard", speaker="speaker_2", text="Thanks.")
    day = seed.done()
    gateway = Gateway(lambda _m, _i: empty(day_summary={"text": "A quiet day.", "cites": []}))
    digest = run(store, day, gateway)
    assert digest["day_summary"] == ("He said 2 things to me today; 2 lines of talk in the"
                                     " room were not said to me. A quiet day."), digest


# --------------------------------- (3) two parts cannot contradict in the join


def test_two_parts_cannot_contradict_in_the_joined_text(store) -> None:
    seed = Seeder(store)
    pad = " ".join(["word"] * 60)
    for n in range(4):
        seed.turn(role="user", source="voice", speaker="Ryan", text=f"morning {n} {pad}")
        seed.turn(role="assistant", text=f"reply {n}")
    seed.gap(90)
    for n in range(4):
        seed.turn(role="user", source="voice", speaker="Ryan", text=f"evening {n} {pad}")
        seed.turn(role="assistant", text=f"reply {n}")
    day = seed.done()
    final = "quiet through the morning, playful by the evening"

    def answer(messages: list[dict[str, Any]], i: int) -> dict[str, Any]:
        user = "\n".join(str(m["content"]) for m in messages if m["role"] == "user")
        first = (TOKEN.findall(user) or ["t1"])[0]
        if "once" in str(messages[0]["content"]).split(".")[0]:
            return empty(emotional_texture={"text": final, "cites": [first]},
                         day_summary={"text": "A day in two halves.", "cites": [first]})
        word = "silent" if i == 0 else "playful"
        return empty(emotional_texture={"text": word, "cites": [first]},
                     day_summary={"text": f"A {word} stretch.", "cites": [first]})

    gateway = Gateway(answer)
    payload, why, _asked = comprehend(store, day, gateway, limit=2000)
    assert payload is not None, why
    assert len(gateway.sent) == 3, [gateway.system(i)[:60] for i in range(len(gateway.sent))]
    assert payload["emotional_texture"] == final, payload["emotional_texture"]
    assert "silent" not in json.dumps(payload), payload
    assert "A day in two halves." in payload["day_summary"]


# ------------------------------------------------ (4) no cut-off text stored


def test_a_text_that_reaches_its_bound_is_kept_cut_at_a_word_end_never_mid_word(store) -> None:
    """BRIEF 974 replaces 952's drop: a text that reaches its guard is kept,
    cut at its last sentence end or whole word (marked), and counted."""
    from mind import cited

    seed = Seeder(store)
    his = seed.turn(role="user", source="voice", speaker="Ryan", text="A long day, honestly.")
    day = seed.done()
    cut = ("The day felt like a " + "long slow walk " * 80)[: cited.guard_of(cited.CLAIM_CHARS)]
    texture = ("quiet and " * 80)[: cited.guard_of(cited.TEXTURE_CHARS)]
    whole = "He said it was a long day."
    gateway = Gateway(lambda _m, _i: empty(
        events=[{"text": cut, "cites": [f"t{his}"]},
                {"text": whole, "cites": [f"t{his}"]},
                #: Cites are data: an item citing nothing is not dropped for it.
                {"text": "It was a Thursday.", "cites": []}],
        emotional_texture={"text": texture, "cites": [f"t{his}"]}))
    payload, why, asked = comprehend(store, day, gateway)
    assert payload is not None, why
    first = payload["events"][0]
    assert first.endswith(cited.CUT_MARK) and cut.startswith(first[:-1].rstrip()), first
    assert payload["events"][1:] == [whole, "It was a Thursday."], payload["events"]
    assert payload["emotional_texture"].endswith("quiet and quiet…"), payload
    assert asked.get("dropped", {}) == {} and asked["texts_cut"] == 2, asked
    #: The bounds hold a whole sentence, and the call's cap is its schema's (942r).
    assert cited.CLAIM_CHARS >= 200 and cited.TEXTURE_CHARS >= 100
    assert becoming.COMPREHEND_CAP == cited.DIGEST_MAX_TOKENS


# ------------------------------- (5) the card writer's rows and instruction


def test_the_card_writers_rows_carry_speaker_and_local_time_and_heard_is_said() -> None:
    from mind import page_cards, pages

    at = morning().astimezone(_dt.UTC)
    shown = [{"token": "r1", "ref": "t7", "kind": pages.K_TURN, "standing": "heard",
              "held": pages.HELD_KEPT, "when": iso(at.timestamp()), "who": "someone",
              "text": "I'm making John a baby card."}]
    body = page_cards.card_messages({"name": "John", "kind": "person"}, shown)
    user = body[-1]["content"]
    local = morning().strftime("%Y-%m-%d %H:%M")
    assert f"[r1] (heard, {pages.K_TURN}, {local}) someone: I'm making John a baby card." \
        in user, user
    system = body[0]["content"]
    #: BRIEF 961 (decision 410): heard rows are no longer shown; the writer
    #: is told overheard talk is not what the page knows.
    assert "Talk overheard in the room is not shown to you" in system
    assert "never cite them" in system
    #: A digest line is frame, never a citable token.
    page = {"digests": [{"id": "g1", "from": "a", "to": "b", "refs": ["t7"],
                         "lines": [{"text": "x", "refs": ["t7"]}]}]}
    assert page_cards._cited(["d1.1"], page_cards._by_token(page, shown)) == []


# ------------------ (6) the summariser's rows: speaker once, local time once


def test_the_summarisers_turn_rows_carry_the_resolved_speaker_and_local_time(store) -> None:
    seed = Seeder(store)
    his = seed.turn(role="user", source="voice", speaker="Ryan", text="Hi there.")
    mine = seed.turn(role="assistant", text="Hello!")
    other = seed.turn(role="user", source="voice", speaker="speaker_3",
                      text="I'm making John a baby card.")
    day = seed.done()
    gateway = Gateway(lambda _m, _i: empty())
    payload, why, _asked = comprehend(store, day, gateway)
    assert payload is not None, why
    today = section(gateway.user(0), "## Today, whole")
    stamp = [(morning() + _dt.timedelta(minutes=n)).strftime("%H:%M") for n in range(3)]
    assert f"[t{his}] {stamp[0]} Ryan: Hi there." in today, today
    assert f"[t{mine}] {stamp[1]} me: Hello!" in today, today
    #: An unbound diarizer tag is a speaker not known, never a name of its own.
    assert f"[t{other}] {stamp[2]} someone: I'm making John a baby card." in today, today
    assert "speaker_3" not in today


# ------------------------------------------- the dry-run tool stores nothing


def _tool() -> Any:
    import importlib.util
    import sys
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "tools" / "remake_952_days.py"
    spec = importlib.util.spec_from_file_location("remake_952_days", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_the_dry_run_tool_writes_each_claim_with_its_rows_and_stores_nothing(
        tmp_path, monkeypatch) -> None:
    monkeypatch.delenv(daynotes.MEMORY_DIR_ENV, raising=False)
    db = tmp_path / "hexapod.db"
    with Store.open(db) as handle:
        seed = Seeder(handle)
        his = seed.turn(role="user", source="voice", speaker="Ryan", text="I fixed the bin lid.")
        heard = seed.turn(role="user", source="overheard", speaker="speaker_2",
                          text="The quarterly numbers are due.")
        day = seed.done()
    before = db.read_bytes()
    gateway = Gateway(lambda _m, _i: empty(
        events=[{"text": "Ryan fixed the bin lid.", "cites": [f"t{his}"]}],
        overheard=[{"text": "Talk of quarterly numbers.", "cites": [f"t{heard}"]}]))
    tool = _tool()
    assert tool.SESSION != LIVE
    journal = tmp_path / "j.jsonl"
    out = tool.run(str(db), [day], gateway, journal=str(journal))
    assert db.read_bytes() == before
    (made,) = out
    assert made["ok"] is True, made
    event = next(c for c in made["claims"] if c["field"] == "events")
    (cite,) = event["cites"]
    assert cite["id"] == his and cite["who"] == "Ryan" and cite["overheard"] is False
    assert cite["text"] == "I fixed the bin lid." and len(cite["at"]) == 16
    (over,) = made["overheard"]
    assert over["cites"][0]["overheard"] is True
    assert made["episode"]["claims"] and "Overheard in the room" in made["episode"]["digest_text"]
    assert made["dropped"] == []
    again = tool.run(str(db), [day], Gateway(lambda _m, _i: {}), journal=str(journal))
    assert again[0]["claims"] == made["claims"]
