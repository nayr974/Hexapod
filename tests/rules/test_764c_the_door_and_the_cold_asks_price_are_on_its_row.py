"""BRIEF 764 (4a, 4b): WHY AN ITEM WAS A CANDIDATE, AND WHAT PRICED A COLD
ASK, ARE WRITTEN ON ITS ROW.

(4a) A camera-only item passes the JOINS door, the UNUSUAL door or none
(`worth.door_of`); that was decided each tick and written nowhere. (4b) A cold
ask's price (740: its base times its consequence, set by its ground and kind)
was likewise read nowhere. Both now ride on the agenda row, stamped at the
collect. Each fails on d49fc9185.
"""

from __future__ import annotations

import time

import pytest
from brain.store import Store

from mind import agenda, worth

KEY = "curiosity.which-bulb-is-in-the-hall-lamp"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


def _row(ident, origin="curiosity", **extra):
    now = time.time()
    return {"id": ident, "subject": ident, "origin": origin, "target": None,
            "best_moment": "any", "value": 9.0, "shelf_life_s": 86400.0, "must_by": None,
            "why": "", "store_key": "", "topic_key": "", "created_ts": now, **extra}


def test_4a_the_door_a_camera_only_item_passed_is_on_its_row(store):
    state = {"items": [
        _row("unusual", origin="notice", **{worth.CAMERA_FIELD: True,
                                            worth.UNUSUAL_FIELD: 1.0}),
        _row("joined", origin="reaction", immediate=agenda.IMMEDIATE_CONVERSATION,
             **{worth.CAMERA_FIELD: True}),
        _row("shut", origin="notice", **{worth.CAMERA_FIELD: True}),
        _row("told", origin="topic", **{worth.CAMERA_FIELD: False})]}
    agenda.stamp_door_and_price(store, state, now=time.time())
    doors = {r["id"]: r.get(agenda.DOOR_FIELD) for r in state["items"]}
    assert doors == {"unusual": "unusual", "joined": "joins", "shut": "none", "told": None}


def test_4b_a_cold_asks_price_terms_and_ground_are_on_its_row(store):
    state = {"items": [
        _row("camera", **{worth.CAMERA_FIELD: True, worth.GROUND_FIELD: "seen",
                          worth.KIND_FIELD: "thing"}),
        _row("his", **{worth.GROUND_FIELD: "told", worth.KIND_FIELD: "thing"}),
        _row("not-an-ask", origin="topic")]}
    agenda.stamp_door_and_price(store, state, now=time.time())
    price = {r["id"]: r.get(agenda.ASK_PRICE_FIELD) for r in state["items"]}
    assert price["camera"]["base"] == 5.0 and price["camera"]["consequence"] == 0.3
    assert price["camera"]["ground"] == "seen" and price["camera"]["value"] == 1.5
    assert price["his"]["consequence"] == 1.0 and price["his"]["ground"] == "told"
    assert price["not-an-ask"] is None


def test_the_collect_writes_them(store):
    now = time.time()
    store.set("state", KEY, {"json": {"question": "Which bulb is in the hall lamp?",
                                      "status": "open", "kind": "question",
                                      "origin": "live"}}, writer="test")
    state = agenda.load(store, now=now)
    agenda.add(state, agenda.Item(subject=KEY, origin="curiosity", store_key=KEY), now=now)
    agenda.save(store, state)
    agenda.collect(store, now=now + 1, writers=())
    row = store.get("state", agenda.STATE)["json"]["items"][0]
    assert row[agenda.ASK_PRICE_FIELD]["base"] == 5.0
