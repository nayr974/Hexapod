"""Brief 722: words it reaches for too often can be turned down (Ryan, through
planning: "can we put a setting the console for words with negative
modifiers? There are some things it too frequently goes for").

Every test drives the real halves: the console mounted for real over a
temporary store, and a real `RunEngine` whose request is built and serialised
by the gateway's own `_body`. The tokenizer is a DOUBLE with the byte-level
shape of Tier A's `/tokenize` (`Ġ` for a leading space, `Ċ` for a newline):
a word's first token is its space and first five letters, the rest three
letters at a time -- so `delightful` and `delight` share a first token, the
way a real BPE vocabulary shares one.

* the expansion: three forms, the FIRST token biased, a ban as `bad_words`;
* a first token shared with a common other word is not biased, and the PUT
  warns (409, five words named) before anything is saved;
* SPEAKING by default, THINKING when ticked, never JUDGING or DESCRIBING;
* the request body carries `logit_bias` / `bad_words`; the `turn_request` row
  records what was sent;
* each change is ONE ledger row with the old and new list; 400s;
* the helper: its most-used words and phrases against his rate.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import sqlite3
from types import SimpleNamespace
from typing import Any

import pytest
from brain.app import Config
from brain.console import EventBus, mount_console
from brain.console import word_bias as wbmod
from brain.gateway.gateway import _body
from brain.gateway.types import TierConfig
from brain.store import Store
from brain.turn import sampling as smod
from brain.turn import word_bias as wb
from brain.turn.engine import RunEngine
from brain.turn.states import INNER_LIFE_TRIGGER
from brain.turn.turns import Run, Turn
from fastapi import FastAPI
from fastapi.testclient import TestClient

TOKEN = "console-token-for-the-word-bias-tests"
KNOB = "turn.word_bias"
TIER_A = TierConfig(base_url="http://127.0.0.1:9000", served_model_name="tier-a")
SESSION = "reachy"


class FakeTokenizer:
    """Byte-level-shaped ids and strings, deterministic, no network."""

    #: A clitic is its own pre-token (`one's` is ` one` + `'s`), as in Qwen's.
    PRE = re.compile(r"\n|'[a-z]+| ?[A-Za-z-]+|[^\sA-Za-z'-]+| ")

    def __init__(self) -> None:
        self.vocab: dict[str, int] = {}
        self.calls = 0

    def _id(self, piece: str) -> int:
        return self.vocab.setdefault(piece, 1000 + len(self.vocab))

    def __call__(self, text: str) -> tuple[list[int], list[str]]:
        self.calls += 1
        pieces: list[str] = []
        for pre in self.PRE.findall(text):
            if pre == "\n" or not pre.strip():
                pieces.append(pre)
                continue
            lead = 6 if pre.startswith(" ") else 5
            pieces.append(pre[:lead])
            rest = pre[lead:]
            pieces.extend(rest[i:i + 3] for i in range(0, len(rest), 3))
        ids = [self._id(p) for p in pieces]
        strs = [p.replace(" ", "Ġ").replace("\n", "Ċ") for p in pieces]
        return ids, strs


@pytest.fixture
def store(tmp_path) -> Store:
    """A temporary store. NEVER the live one."""
    with Store.open(tmp_path / "hexapod.db") as opened:
        opened.test_path = tmp_path / "hexapod.db"
        yield opened


NOW = dt.datetime(2030, 6, 1, 12, 0, tzinfo=dt.UTC)


def _iso(at: dt.datetime) -> str:
    return at.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _engine(store: Any = None) -> RunEngine:
    cfg = Config.from_env({"BRAIN_TURN_TEMPERATURE": "0.7"})
    return RunEngine(store=store, gateway=object(), assembler=None,
                     thinking=False, sampling=cfg.turn_sampling)


def _console(store: Store, engine: Any, tmp_path, *, encode: Any = None,
             now: dt.datetime = NOW) -> tuple[TestClient, Any]:
    app = FastAPI()
    static = tmp_path / "console"
    static.mkdir(parents=True, exist_ok=True)
    (static / "index.html").write_text("<h1>not built here</h1>", encoding="utf-8")
    api = mount_console(
        app, store=store, bus=EventBus(), token=TOKEN, session_id=SESSION,
        static_dir=static, brain=SimpleNamespace(engine=engine),
    )
    assert api is not None
    api.word_bias_encode = encode if encode is not None else FakeTokenizer()
    api.word_bias_now = lambda: now
    return TestClient(app), api


def _auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}


def _say(store: Store, text: str, *, at: dt.datetime, his: bool = False) -> None:
    """One row of the conversation, at `at` (derived from the test's NOW)."""
    row: dict[str, Any] = {"ts": _iso(at), "session_id": SESSION,
                           "role": "user" if his else "assistant", "text": text}
    if his:
        row["source"] = "voice"
    else:
        row["speech_outcome"] = "spoken"
    rid = store.append("turns", {k: v for k, v in row.items() if k != "ts"}, writer="test")
    #: `ts` is the store's to write; the row's day is set from the test's NOW.
    con = sqlite3.connect(store.test_path)
    try:
        con.execute("UPDATE turns SET ts = ? WHERE id = ?", (row["ts"], rid))
        con.commit()
    finally:
        con.close()


_SEQ = iter(range(1, 10_000))


def _run(**turn: Any) -> Run:
    n = next(_SEQ)
    t = Turn(text="Is the kettle on?", session_id="s-wb", **turn)
    run = Run(run_id=f"r-wb-{n}", session_id="s-wb", turn=t, generation=0, started_at=0.0)
    run.tool_specs = None
    return run


def _wire(engine: RunEngine, **turn: Any) -> dict[str, Any]:
    return _body(TIER_A, engine._request_for(_run(**turn)), stream=True)


def _ledger(store: Store, event: str) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", order="id asc")
            if (r.get("json") or {}).get("event") == event]


def _put(client: TestClient, entries: list[dict[str, Any]]):
    return client.put("/api/turn/word_bias", headers=_auth(), json={"entries": entries})


# ----------------------------------------------------------- the expansion


def test_an_entry_expands_to_four_forms_and_biases_the_first_token_only():
    enc = FakeTokenizer()
    entry = wbmod.check_entries([{"text": "honestly", "strength": "medium"}])[0]
    out = wb.expand(entry, enc, {}, wb.encode_common(enc, {}))
    assert [(f["kind"], f["form"]) for f in out["forms"]] == [
        ("space", " honestly"), ("space_capital", " Honestly"),
        ("sentence_initial", "Honestly"), ("bare", "honestly")]
    for f in out["forms"]:
        assert len(f["ids"]) == 2
        assert f["turned"] == f["ids"][:1]
        assert f["biased"] and not f["shared_with"]
    groups = wb.compile_groups([out])
    assert groups["speaking"]["logit_bias"] == {
        str(f["ids"][0]): wb.STRENGTHS["medium"] for f in out["forms"]}
    assert groups["speaking"]["bad_words"] == []
    assert "thinking" not in groups


def test_a_ban_is_bad_words_and_never_a_bias():
    enc = FakeTokenizer()
    entry = wbmod.check_entries([{"text": "to be honest", "strength": "ban"}])[0]
    out = wb.expand(entry, enc, {}, wb.encode_common(enc, {}))
    groups = wb.compile_groups([out])
    assert groups["speaking"]["logit_bias"] == {}
    assert groups["speaking"]["bad_words"] == [" to be honest", " To be honest",
                                               "To be honest", "to be honest"]


def test_the_common_batch_splits_back_into_one_id_list_per_word():
    enc = FakeTokenizer()
    common = {"delight": 4, "delightful": 3, "kettle": 9}
    encoded = wb.encode_common(enc, common)
    for kind in wb.FORM_KINDS:
        for word in common:
            assert encoded[kind][word] == enc(wb.word_form(kind, word))[0], (kind, word)


# --------------------------------------------- shared first token: the warning


def _shared_corpus(store: Store) -> None:
    """`delight` and six other `delig...` words, so `delightful`'s first token
    is shared; counts differ so the five named are the five most frequent."""
    at = NOW - dt.timedelta(days=2)
    words = {"delight": 9, "delighted": 8, "delights": 7, "deligate": 6, "deliger": 5,
             "deligent": 4, "deligo": 3, "kettle": 3}
    for word, n in words.items():
        for _ in range(n):
            _say(store, f"The {word} is here.", at=at, his=True)


def test_a_shared_first_token_warns_before_saving_naming_five_words(store, tmp_path):
    _shared_corpus(store)
    engine = _engine()
    client, _ = _console(store, engine, tmp_path)
    entries = [{"text": "delightful", "strength": "strong"}]

    preview = client.post("/api/turn/word_bias/preview", headers=_auth(),
                          json={"entries": entries})
    assert preview.status_code == 200, preview.text
    warn = preview.json()["warnings"]
    assert len(warn) == 1
    assert warn[0]["would_also_turn_down"] == ["delight", "delighted", "delights",
                                               "deligate", "deliger"]

    r = _put(client, entries)
    assert r.status_code == 409, r.text
    assert r.json()["error"]["detail"]["warnings"][0]["would_also_turn_down"][:1] == ["delight"]
    #: Nothing was written and nothing installed.
    assert store.get("knobs", KNOB) is None
    assert "logit_bias" not in _wire(engine)
    assert _ledger(store, "word_bias") == []


def test_an_acknowledged_shared_token_is_saved_but_not_biased_unless_included(
        store, tmp_path):
    _shared_corpus(store)
    engine = _engine()
    client, _ = _console(store, engine, tmp_path)
    r = _put(client, [{"text": "delightful", "strength": "strong", "acknowledged": True}])
    assert r.status_code == 200, r.text
    forms = r.json()["entries"][0]["forms"]
    assert all(not f["biased"] for f in forms if f["shared_with"])
    lowered = [f for f in forms if f["kind"] == "space"][0]
    assert lowered["shared_with"] and not lowered["biased"]
    sent = _wire(engine).get("logit_bias", {})
    assert str(lowered["turned"][0]) not in sent

    r = _put(client, [{"text": "delightful", "strength": "strong", "acknowledged": True,
                       "shared": "include"}])
    assert r.status_code == 200, r.text
    assert _wire(engine)["logit_bias"][str(lowered["turned"][0])] == wb.STRENGTHS["strong"]


# ------------------------------------------------------------ group scoping


def test_speaking_by_default_thinking_only_when_ticked(store, tmp_path):
    engine = _engine()
    client, _ = _console(store, engine, tmp_path)
    assert _put(client, [{"text": "honestly", "strength": "light"},
                         {"text": "certainly", "strength": "ban", "thinking": True}]
                ).status_code == 200

    spoken = _wire(engine)
    assert len(spoken["logit_bias"]) == 4
    assert set(spoken["logit_bias"].values()) == {wb.STRENGTHS["light"]}
    assert spoken["bad_words"] == [" certainly", " Certainly", "Certainly", "certainly"]

    thought = _wire(engine, trigger=INNER_LIFE_TRIGGER)
    assert "logit_bias" not in thought
    assert thought["bad_words"] == [" certainly", " Certainly", "Certainly", "certainly"]


@pytest.mark.parametrize("work", [smod.JUDGING, smod.DESCRIBING, smod.THINKING,
                                  smod.ON_CARD, smod.VALIDATED, smod.PINNED])
def test_never_judging_or_describing_nor_any_table_caller(store, tmp_path, work):
    engine = _engine()
    client, _ = _console(store, engine, tmp_path)
    assert _put(client, [{"text": "honestly", "strength": "strong", "thinking": True}]
                ).status_code == 200
    #: Every caller that reads the table (THINKING's Tier B callers included)
    #: sends no word list: the list rides the turn engine alone.
    kwargs = smod.request_kwargs(work)
    assert "logit_bias" not in kwargs and "bad_words" not in kwargs
    if work != smod.THINKING:
        assert wb.request_fields(engine.word_bias, work) == {}


# --------------------------------------------- the body, the row, the ledger


def test_the_request_body_carries_logit_bias_and_bad_words_and_the_row_records_them(
        store, tmp_path):
    engine = _engine(store)
    client, _ = _console(store, engine, tmp_path)
    assert "logit_bias" not in _wire(engine) and "bad_words" not in _wire(engine)
    assert _put(client, [{"text": "honestly", "strength": "medium"},
                         {"text": "certainly", "strength": "ban"}]).status_code == 200
    body = _wire(engine)
    assert all(isinstance(k, str) and k.isdigit() for k in body["logit_bias"])
    assert set(body["logit_bias"].values()) == {wb.STRENGTHS["medium"]}
    assert body["bad_words"] == [" certainly", " Certainly", "Certainly", "certainly"]

    rows = [r["json"] for r in store.query("ledger", order="id asc")
            if (r.get("json") or {}).get("event") == "turn_request"]
    last = rows[-1]
    assert last["sampling"]["logit_bias"] == body["logit_bias"]
    assert last["sampling"]["bad_words"] == body["bad_words"]
    assert last["word_bias"] == [{"text": "honestly", "strength": "medium"},
                                 {"text": "certainly", "strength": "ban"}]
    #: A run with no list records None, a real state.
    assert rows[0]["word_bias"] is None


def test_each_change_is_one_ledger_row_with_old_and_new(store, tmp_path):
    engine = _engine()
    client, _ = _console(store, engine, tmp_path)
    assert _put(client, [{"text": "honestly", "strength": "light"}]).status_code == 200
    assert _put(client, [{"text": "honestly", "strength": "strong"},
                         {"text": "indeed", "strength": "ban"}]).status_code == 200
    rows = _ledger(store, "word_bias")
    assert len(rows) == 2
    assert rows[0]["old"] == []
    assert [(e["text"], e["strength"]) for e in rows[0]["new"]] == [("honestly", "light")]
    assert [(e["text"], e["strength"]) for e in rows[1]["old"]] == [("honestly", "light")]
    assert [(e["text"], e["strength"]) for e in rows[1]["new"]] == [
        ("honestly", "strong"), ("indeed", "ban")]
    assert rows[1]["in_use"]["speaking"]["bad_words"] == [" indeed", " Indeed", "Indeed", "indeed"]


@pytest.mark.parametrize("entries", [
    "honestly",
    [{"text": "", "strength": "light"}],
    [{"text": "one two three four", "strength": "light"}],
    [{"text": "x" * 41, "strength": "light"}],
    [{"text": "honest!", "strength": "light"}],
    [{"text": "honestly", "strength": "gentle"}],
    [{"text": "honestly", "strength": "light", "thinking": "yes"}],
    [{"text": "honestly", "strength": "light", "shared": "always"}],
    [{"text": "honestly", "strength": "light", "colour": "red"}],
    [{"text": "honestly", "strength": "light"}, {"text": "Honestly", "strength": "ban"}],
    [{"text": f"word{chr(97 + i % 26)}{chr(97 + i // 26)}", "strength": "light"}
     for i in range(25)],
])
def test_a_refused_list_is_a_400_and_changes_nothing(store, tmp_path, entries):
    engine = _engine()
    client, _ = _console(store, engine, tmp_path)
    r = _put(client, entries)
    assert r.status_code == 400, r.text
    assert store.get("knobs", KNOB) is None
    assert engine.word_bias == {}
    assert _ledger(store, "word_bias") == []


def test_an_unknown_body_field_is_a_400(store, tmp_path):
    client, _ = _console(store, _engine(), tmp_path)
    r = client.put("/api/turn/word_bias", headers=_auth(), json={"words": []})
    assert r.status_code == 400


# ------------------------------------------------------- next reply, restart


def test_next_reply_without_a_restart_and_a_new_mount_installs_the_row(store, tmp_path):
    engine = _engine()
    client, _ = _console(store, engine, tmp_path)
    assert _put(client, [{"text": "honestly", "strength": "medium"}]).status_code == 200
    first = _wire(engine)["logit_bias"]
    fresh = _engine()
    _console(store, fresh, tmp_path / "again")
    assert _wire(fresh)["logit_bias"] == first
    assert _put(client, []).status_code == 200
    assert "logit_bias" not in _wire(engine)


def test_the_knob_route_hands_the_row_to_the_same_validation(store, tmp_path):
    engine = _engine()
    client, _ = _console(store, engine, tmp_path)
    assert _put(client, []).status_code == 200
    bad = client.put(f"/api/knobs/{KNOB}", headers=_auth(),
                     json={"value": json.dumps({"entries": [{"text": "x!", "strength": "light"}]})})
    assert bad.status_code == 400
    ok = client.put(f"/api/knobs/{KNOB}", headers=_auth(),
                    json={"value": {"entries": [{"text": "honestly", "strength": "ban"}]}})
    assert ok.status_code == 200, ok.text
    assert _wire(engine)["bad_words"] == [" honestly", " Honestly", "Honestly", "honestly"]
    assert len(_ledger(store, "word_bias")) == 2


# ------------------------------------------------------- rates and the helper


def test_the_card_shows_each_entrys_rate_before_and_since(store, tmp_path):
    added = NOW - dt.timedelta(days=1)
    for i in range(4):
        _say(store, "Honestly, the kettle is on.", at=added - dt.timedelta(hours=i + 1))
    _say(store, "The kettle is on.", at=added + dt.timedelta(hours=2))
    engine = _engine()
    client, _ = _console(store, engine, tmp_path, now=added)
    assert _put(client, [{"text": "honestly", "strength": "light"}]).status_code == 200
    client2, api = _console(store, engine, tmp_path / "later", now=NOW)
    view = client2.get("/api/turn/word_bias", headers=_auth()).json()
    rate = view["rates"][0]
    assert rate["added_at"] == _iso(added)
    assert rate["before"]["uses"] == 4 and rate["before"]["words"] == 20
    assert rate["before"]["per_1000"] == 200.0
    assert rate["since"]["uses"] == 0 and rate["since"]["replies"] == 1


def test_the_helper_ranks_its_words_and_phrases_against_his_rate(store, tmp_path):
    at = NOW - dt.timedelta(days=1)
    for _ in range(6):
        _say(store, "[EMOTION:happy] Fair enough, the kettle is still on.", at=at)
        _say(store, "is the kettle on", at=at, his=True)
    _say(store, "Fair enough.", at=NOW - dt.timedelta(days=9))
    client, _ = _console(store, _engine(), tmp_path)
    r = client.get("/api/turn/word_bias/helper", headers=_auth())
    assert r.status_code == 200, r.text
    top = {row["text"]: row for row in r.json()["top"]}
    assert top["fair enough"]["its_uses"] == 6          # the 9-day-old line is out
    assert top["kettle"]["his_uses"] == 6
    assert top["fair"]["his_per_1000"] == 0.0
    assert "emotion" not in top and "happy" not in top  # tags are not speech
    assert "the" not in top and "is the" not in top     # function words alone
    assert len(r.json()["top"]) <= 30


def test_the_entrys_own_possessive_is_not_another_word():
    """Live, `one`'s three forms were all 'shared' with `one's` (the clitic
    is its own token): the same word, so not a word it would also turn down."""
    enc = FakeTokenizer()
    common = {"one's": 5, "onerous": 4}
    entry = wbmod.check_entries([{"text": "one", "strength": "light"}])[0]
    out = wb.expand(entry, enc, common, wb.encode_common(enc, common))
    space = out["forms"][0]
    assert "one's" not in space["shared_with"]
    assert space["biased"] is True


def test_the_bare_lower_case_form_is_turned_down_too():
    """Live control (bench/722/control_722.txt): asked for one word, Tier A
    answered bare `still`, token 41933 -- no leading space, lower case -- which
    none of the three spaced/capitalised forms covers, so a bias on 1990, 15896
    and 22597 left it untouched 3 of 3. The ids are Tier A's own."""
    live = {" still": [1990], " Still": [15896], "Still": [22597], "still": [41933]}

    def encode(text: str) -> tuple[list[int], list[str]]:
        ids = live[text]
        return ids, [text.replace(" ", "Ġ")]

    entry = wbmod.check_entries([{"text": "still", "strength": "strong"}])[0]
    out = wb.expand(entry, encode, {}, {})
    assert "still" in [f["form"] for f in out["forms"]]
    sent = wb.request_fields(wb.compile_groups([out]), wb.SPEAKING)["logit_bias"]
    assert sent["41933"] == wb.STRENGTHS["strong"]
    assert set(sent) == {"1990", "15896", "22597", "41933"}


def test_the_scale_is_two_five_fifteen_and_a_ban():
    assert wb.STRENGTHS == {"light": -2.0, "medium": -5.0, "strong": -15.0, "ban": None}
