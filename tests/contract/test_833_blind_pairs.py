"""Brief 833: his blind judgement of 787's description pairs on the Yardstick page.

`GET /api/yardstick/pairs` serves the pairs read from
`<yardstick root>/blind_pairs/` (787's `pairs.jsonl` and `pairs_key.json`),
only those whose two texts differ, each with its sides flipped per pair
server-side; no response of the console names an arm or carries the key,
except the tally by arm once every pair is answered or he asks for it.
`POST /api/yardstick/pairs/answer` writes one `yardstick.pair` ledger row
with the pair id and the hidden arms resolved from the key. Every bad input is
a 400.

The arm names here are distinctive tokens, so "absent from the response" is a
substring check that cannot pass by accident.
"""

from __future__ import annotations

import json
import pathlib
from typing import Any

import pytest
from brain.console import mount_console
from brain.store import Store
from fastapi import FastAPI
from fastapi.testclient import TestClient

TOKEN = "console-token-for-the-tests"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
CURRENT = "ARMCURRENTQX"
CHALLENGERS = ("ARMCHALLENGERJV", "ARMCHALLENGERKW")
N_PAIRS = 40
SAME_IDS = ("p003", "p017", "p031")


def _texts(n: int) -> tuple[str, str]:
    return f"DOING: reading at the desk {n}\nEVENT: NONE", f"DOING: typing {n}\nEVENT: NONE"


def _write_pairs(root: pathlib.Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    pairs: list[dict[str, Any]] = []
    key: dict[str, Any] = {"current": CURRENT, "arms": list(CHALLENGERS), "pairs": {}}
    for n in range(1, N_PAIRS + 1):
        pid = f"p{n:03d}"
        a, b = _texts(n)
        if pid in SAME_IDS:
            b = a
        pairs.append({"pair": pid, "clip": f"clip-{n:02d}", "a": a, "b": b})
        other = CHALLENGERS[n % 2]
        key["pairs"][pid] = ({"a": CURRENT, "b": other} if n % 3 else
                             {"a": other, "b": CURRENT})
    d = root / "blind_pairs"
    d.mkdir(parents=True, mode=0o700)
    (d / "pairs.jsonl").write_text("".join(json.dumps(p) + "\n" for p in pairs), "utf-8")
    (d / "pairs_key.json").write_text(json.dumps(key, indent=1), "utf-8")
    return pairs, key


@pytest.fixture
def rig(tmp_path: pathlib.Path):
    store = Store.open(tmp_path / "brain.db")
    app = FastAPI()
    api = mount_console(app, store=store, token=TOKEN, session_id="reachy",
                        serve_static=False, seed_knobs=False)
    api.yardstick_dir = tmp_path / "yardstick"
    pairs, key = _write_pairs(api.yardstick_dir)
    with TestClient(app) as client:
        yield client, store, pairs, key, api
    store.close()


def _get(client: TestClient, **params: str) -> dict[str, Any]:
    r = client.get("/api/yardstick/pairs", headers=AUTH, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def _answer(client: TestClient, **body: Any):
    return client.post("/api/yardstick/pairs/answer", headers=AUTH, json=body)


def _rows(store: Store) -> list[dict[str, Any]]:
    return list(store.query("ledger", where={"source": "console", "event": "yardstick.pair"},
                            order="id"))


def _no_key(text: str, key: dict[str, Any]) -> None:
    for arm in (CURRENT, *CHALLENGERS):
        assert arm not in text, f"{arm} leaked"
    assert "left_arm" not in text and "right_arm" not in text and "better_arm" not in text
    assert json.dumps(key["pairs"]) not in text


def test_an_answer_writes_one_row_with_the_pair_and_the_hidden_arms_resolved(rig) -> None:
    client, store, pairs, key, _ = rig
    got = _get(client)
    shown = next(p for p in got["pairs"] if p["pair"] == "p004")
    raw = next(p for p in pairs if p["pair"] == "p004")
    arms = key["pairs"]["p004"]
    left_arm = arms["a"] if shown["left"] == raw["a"] else arms["b"]
    right_arm = arms["b"] if left_arm == arms["a"] else arms["a"]
    r = _answer(client, pair="p004", answer="right", note="  the right one names the controller ")
    assert r.status_code == 200, r.text
    rows = _rows(store)
    assert len(rows) == 1
    body = rows[0]["json"]
    assert body["pair"] == "p004" and body["clip"] == raw["clip"] and body["answer"] == "right"
    assert body["left_arm"] == left_arm and body["right_arm"] == right_arm
    assert body["better_arm"] == right_arm and body["current"] == CURRENT
    assert body["note"] == "the right one names the controller"
    assert rows[0]["writer"]
    # "same" and "both wrong" name no better arm; a re-answer is a new row.
    assert _answer(client, pair="p004", answer="both_wrong").status_code == 200
    rows = _rows(store)
    assert len(rows) == 2 and rows[1]["json"]["better_arm"] is None
    assert _get(client)["progress"]["answered"] == 1


def test_an_identical_text_pair_is_never_served(rig) -> None:
    client, store, pairs, _, _ = rig
    got = _get(client)
    ids = {p["pair"] for p in got["pairs"]}
    assert not ids & set(SAME_IDS)
    assert len(ids) == got["total"] == got["returned"] == N_PAIRS - len(SAME_IDS)
    assert got["held"] == N_PAIRS
    for p in got["pairs"]:
        assert p["left"] != p["right"]
    for pid in SAME_IDS:
        r = _answer(client, pair=pid, answer="same")
        assert r.status_code == 400 and "pair" in r.text
    assert _rows(store) == []


def test_the_sides_are_flipped_per_pair_and_stay_put(rig) -> None:
    client, _, pairs, _, _ = rig
    raw = {p["pair"]: p for p in pairs}
    first = _get(client)["pairs"]
    flipped = [p["left"] == raw[p["pair"]]["b"] for p in first]
    assert any(flipped) and not all(flipped)
    assert _get(client)["pairs"] == first


def test_the_key_is_absent_from_every_response(rig) -> None:
    client, _, _, key, _ = rig
    _no_key(client.get("/api/yardstick/pairs", headers=AUTH).text, key)
    r = _answer(client, pair="p001", answer="left", note="n")
    assert r.status_code == 200
    _no_key(r.text, key)
    _no_key(client.get("/api/yardstick/pairs", headers=AUTH, params={"tally": "0"}).text, key)
    _no_key(client.get("/api/yardstick", headers=AUTH).text, key)
    for bad in ({"pair": "p999", "answer": "left"}, {"pair": "p003", "answer": "left"},
                {"pair": "p001", "answer": "ARMCURRENTQX"}):
        r = _answer(client, **bad)
        assert r.status_code == 400
        assert "ARMCHALLENGER" not in r.text and "left_arm" not in r.text


def test_a_bad_pair_id_is_400(rig) -> None:
    client, store, _, _, _ = rig
    for pid in ("p999", "x001", "", "p1", "../pairs_key", 4, None, ["p001"], "p0001" * 20):
        r = _answer(client, pair=pid, answer="left")
        assert r.status_code == 400, (pid, r.text)
        assert r.json()["error"]["detail"]["field"] == "pair"
    assert _rows(store) == []


def test_every_other_bad_input_is_400(rig) -> None:
    client, store, _, _, _ = rig
    for body, field in (({"pair": "p001", "answer": "better"}, "answer"),
                        ({"pair": "p001"}, "answer"),
                        ({"pair": "p001", "answer": "left", "note": 7}, "note"),
                        ({"pair": "p001", "answer": "left", "note": "x" * 281}, "note"),
                        ({"pair": "p001", "answer": "left", "arm": "A0"}, "arm")):
        r = _answer(client, **body)
        assert r.status_code == 400, (body, r.text)
        assert r.json()["error"]["detail"]["field"] == field
    for raw in ('["p001"]', '"p001"', "{not json"):
        r = client.post("/api/yardstick/pairs/answer", headers={**AUTH,
                        "Content-Type": "application/json"}, content=raw)
        assert r.status_code == 400, raw
    for params in ({"tally": "yes"}, {"tally": "2"}, {"pair": "p001"}):
        r = client.get("/api/yardstick/pairs", headers=AUTH, params=params)
        assert r.status_code == 400, params
    assert _rows(store) == []


def test_the_tally_is_shown_only_when_all_are_answered_or_asked_for(rig) -> None:
    client, _, _, key, _ = rig
    got = _get(client)
    assert got["tally"] is None
    served = got["pairs"]
    for i, p in enumerate(served[:-1]):
        assert _answer(client, pair=p["pair"], answer=("left", "right", "same", "both_wrong")[i % 4]
                       ).status_code == 200
    assert _get(client)["tally"] is None
    asked = _get(client, tally="1")["tally"]
    assert asked is not None and asked["current"] == CURRENT
    assert _answer(client, pair=served[-1]["pair"], answer="same").status_code == 200
    tally = _get(client)["tally"]
    assert tally is not None and set(tally["arms"]) == set(CHALLENGERS)
    cells = tally["arms"].values()
    assert sum(c["pairs"] for c in cells) == len(served)
    assert sum(c["answered"] for c in cells) == len(served)
    assert sum(c["better"] + c["current_better"] + c["same"] + c["both_wrong"]
               for c in cells) == len(served)
    # still no per-pair mapping, even with the tally
    text = client.get("/api/yardstick/pairs", headers=AUTH).text
    assert "left_arm" not in text and json.dumps(key["pairs"]) not in text


def test_the_tally_counts_the_side_he_chose(rig) -> None:
    client, _, pairs, key, _ = rig
    raw = {p["pair"]: p for p in pairs}
    shown = {p["pair"]: p for p in _get(client)["pairs"]}
    for pid, p in shown.items():
        arms = key["pairs"][pid]
        left_arm = arms["a"] if p["left"] == raw[pid]["a"] else arms["b"]
        assert _answer(client, pair=pid, answer="left" if left_arm == CURRENT else "right"
                       ).status_code == 200
    tally = _get(client)["tally"]
    for cell in tally["arms"].values():
        assert cell["current_better"] == cell["pairs"] and cell["better"] == 0


def test_without_the_files_the_page_says_so_and_an_answer_is_409(rig) -> None:
    client, store, _, _, api = rig
    api.yardstick_dir = api.yardstick_dir.parent / "elsewhere"
    got = _get(client)
    assert got["available"] is False and got["pairs"] == [] and got["tally"] is None
    assert _answer(client, pair="p001", answer="left").status_code == 409
    assert _answer(client, pair="nope", answer="left").status_code == 400
    assert _rows(store) == []


def test_the_frame_count_comes_from_the_frozen_sample(rig) -> None:
    from brain.console import yardstick

    client, store, _, _, _ = rig
    sample = {"clip_ids": ["clip-01"], "clips": {"clip-01": {
        "kind": "clip", "day": "d", "ts": "t", "files": ["a.jpg", "b.jpg", "c.jpg"]}}}
    assert store.set_if("state", yardstick.SAMPLE_KEY, {"json": sample}, expect=None,
                        writer="console")
    frames = {p["clip"]: p["frames"] for p in _get(client)["pairs"]}
    assert frames["clip-01"] == 3 and frames["clip-02"] == 0
