"""BRIEF 952 (decision 375: what was not said to it is not its conversation):
THE DAY'S SUMMARIES SAY ONLY WHAT THEIR ROWS SHOW.

Red first, as the brief lists them:
- an uncited claim is dropped;
- a claim about him citing only an overheard row is dropped;
- "I'm making John a baby card" from an unknown speaker never becomes his news;
- two parts cannot contradict in the joined text.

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

    def complete_json(self, messages, schema, **_kw) -> dict[str, Any]:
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


def told(digest: dict[str, Any]) -> str:
    """Everything the digest says outside its overheard section."""
    parts = [str(digest.get("day_summary") or ""), str(digest.get("emotional_texture") or "")]
    for key in ("events", "themes", "reactions", "questions", "intentions", "subjects"):
        parts += [str(x) for x in digest.get(key) or ()]
    parts += [f"{p.get('name')} {p.get('note')}" for p in digest.get("people") or ()]
    return " | ".join(parts)


# ----------------------------------------------------- an uncited claim is dropped


def test_an_uncited_claim_is_dropped(store) -> None:
    seed = Seeder(store)
    his = seed.turn(role="user", source="voice", speaker="Ryan", text="I fixed the bin lid.")
    seed.turn(role="assistant", text="Nice work on the bin.")
    day = seed.done()
    gateway = Gateway(lambda _m, _i: empty(
        day_summary={"text": "A short talk about the bin.", "cites": [f"t{his}"]},
        events=[{"text": "Ryan fixed the bin lid.", "cites": [f"t{his}"]},
                {"text": "Ryan went skiing.", "cites": []},
                {"text": "A dragon visited.", "cites": ["t99999"]}]))
    digest = run(store, day, gateway)
    assert digest["events"] == ["Ryan fixed the bin lid."], digest["events"]
    assert "skiing" not in told(digest) and "dragon" not in told(digest)
    assert f"[t{his}]" in gateway.user(0)


# ------------------------------ a claim about him citing only overheard is dropped


def test_a_claim_about_him_citing_only_an_overheard_row_is_dropped(store) -> None:
    seed = Seeder(store)
    hello = seed.turn(role="user", source="voice", speaker="Ryan", text="Morning, Reachy.")
    seed.turn(role="assistant", text="Good morning.")
    heard = seed.turn(role="user", source="overheard", speaker="Ryan",
                      text="I think I'm going to quit my job at the end of the month.")
    day = seed.done()
    gateway = Gateway(lambda _m, _i: empty(
        day_summary={"text": "He said good morning.", "cites": [f"t{hello}"]},
        events=[{"text": "Ryan is going to quit his job.", "cites": [f"t{heard}"]}],
        people=[{"name": "Ryan", "note": "plans to quit his job", "cites": [f"t{heard}"]}],
        emotional_texture={"text": "restless", "cites": [f"t{heard}"]},
        overheard=[{"text": "Talk in the room about quitting a job.",
                    "cites": [f"t{heard}"]}]))
    digest = run(store, day, gateway)
    assert "quit" not in told(digest), told(digest)
    assert digest["people"] == [] and digest["emotional_texture"] == ""
    assert [o["text"] for o in digest["overheard"]] == ["Talk in the room about quitting a job."]
    user = gateway.user(0)
    today = user.split("## Today, whole", 1)[1].split("\n## ", 1)[0]
    assert "quit my job" not in today, today
    assert "quit my job" in user.split("## Overheard in the room", 1)[1]


# ------------------------------- an unknown speaker's news never becomes his


@pytest.mark.parametrize("source", ["voice", "overheard"])
def test_an_unknown_speakers_baby_card_never_becomes_his_news(store, source) -> None:
    seed = Seeder(store)
    hello = seed.turn(role="user", source="voice", speaker="Ryan", text="Hi there.")
    seed.turn(role="assistant", text="Hello!")
    card = seed.turn(role="user", source=source, speaker="speaker_3",
                     text="I'm making John a baby card.")
    day = seed.done()
    gateway = Gateway(lambda _m, _i: empty(
        day_summary={"text": "He said hi.", "cites": [f"t{hello}"]},
        events=[{"text": "Ryan is making John a baby card.", "cites": [f"t{card}"]},
                {"text": "He is making a baby card for John.", "cites": [f"t{card}"],
                 "subjects": ["Ryan"]}],
        people=[{"name": "John", "note": "Ryan's friend, a baby on the way",
                 "cites": [f"t{card}"]}],
        subjects=[{"text": "baby card", "cites": [f"t{card}"]}],
        intentions=[{"text": "Ryan wants to finish John's card.", "cites": [f"t{card}"]}]))
    digest = run(store, day, gateway)
    said = told(digest)
    assert "baby" not in said and "John" not in said, said


# ------------- who a claim is about is the call's own answer, not a word list


def test_a_claim_about_alec_saying_he_is_not_about_ryan(store) -> None:
    """Planning's change (decision 371: no hand-kept word list): "he" in a
    claim whose `subjects` name Alec, citing Alec's own words to it, stands."""
    seed = Seeder(store)
    seed.turn(role="user", source="voice", speaker="Ryan", text="This is Alec.")
    alec = seed.turn(role="user", source="voice", speaker="Alec",
                     text="Hi Reachy, I'm moving to Calgary next month.")
    day = seed.done()
    gateway = Gateway(lambda _m, _i: empty(events=[
        {"text": "Alec said he is moving to Calgary next month.", "cites": [f"t{alec}"],
         "subjects": ["Alec"]}]))
    digest = run(store, day, gateway)
    assert digest["events"] == ["Alec said he is moving to Calgary next month."], digest


def test_a_claim_whose_subjects_name_ryan_without_his_turn_is_dropped(store) -> None:
    seed = Seeder(store)
    seed.turn(role="user", source="voice", speaker="Ryan", text="Morning.")
    other = seed.turn(role="user", source="voice", speaker="speaker_4",
                      text="Moving house is exhausting.")
    day = seed.done()
    gateway = Gateway(lambda _m, _i: empty(events=[
        {"text": "Moving house is exhausting.", "cites": [f"t{other}"],
         "subjects": ["Ryan"]}]))
    sections = becoming.gather_corpus(store, day)
    payload, _why, asked = becoming.comprehend(
        Context(target_date=day, data={}, gateway=gateway), sections, day)
    assert payload is not None and payload["events"] == [], payload
    (dropped,) = [d for d in asked["dropped_claims"] if d["field"] == "events"]
    assert dropped["text"] == "Moving house is exhausting."
    assert dropped["reason"] == "about him without his turn"


# ------------------------------- (d, e) the card writer's rows and instruction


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
    assert "Heard means talk in the room that was NOT said to me" in system
    assert "never cite them" in system
    #: A digest line is frame, never a citable token.
    page = {"digests": [{"id": "g1", "from": "a", "to": "b", "refs": ["t7"],
                         "lines": [{"text": "x", "refs": ["t7"]}]}]}
    assert page_cards._cited(["d1.1"], page_cards._by_token(page, shown)) == []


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
        events=[{"text": "Ryan fixed the bin lid.", "cites": [f"t{his}"]},
                {"text": "Ryan has quarterly numbers due.", "cites": [f"t{heard}"]},
                {"text": "It rained.", "cites": []}],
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
    #: Planning's change: the dropped claims, verbatim, each with its reason.
    assert {(d["text"], d["reason"]) for d in made["dropped"]} == {
        ("Ryan has quarterly numbers due.", "overheard only, outside the overheard section"),
        ("It rained.", "uncited")}
    again = tool.run(str(db), [day], Gateway(lambda _m, _i: {}), journal=str(journal))
    assert again[0]["claims"] == made["claims"]


# -------------------------------- two parts cannot contradict in the joined text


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
    sections = becoming.gather_corpus(store, day)
    payload, why, asked = becoming.comprehend(
        Context(target_date=day, data={}, gateway=gateway), sections, day, limit=2000)
    assert payload is not None, why
    assert len(gateway.sent) == 3, [gateway.system(i)[:60] for i in range(len(gateway.sent))]
    assert payload["emotional_texture"] == final, payload["emotional_texture"]
    assert "silent" not in json.dumps(payload), payload
    assert "A day in two halves." in payload["day_summary"]
