"""Task 116: the People page's two routes, the gallery and console enrolment.

`GET /api/perception/gallery` and `POST /api/perception/enroll` were stubs from
task 33 Part C. Every row these tests read is BUILT BY ITS WRITER (CLAUDE.md):

- an anonymous person is `perception.persons_store.LedgerStore.save` over an
  `AnonLedger`, exactly as perception's 60 s pass writes it;
- a crop is `perception.mint_crops.MintCrops.capture`;
- a person named in conversation is the tool's own `write_enrolment`.

Nothing is hand-shaped to look like a row.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest
from brain.console import mount_console
from brain.store import Store
from brain.tools import enrolment
from fastapi import FastAPI
from fastapi.testclient import TestClient
from perception.persons import AnonLedger, Person, Prototype
from perception.persons_store import LedgerStore

from perception import mint_crops as mc

TOKEN = "console-token-for-the-tests"
NOW = 1_790_000_000.0


def auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def rig(tmp_path: Path):
    app = FastAPI()
    with Store.open(tmp_path / "hexapod.db") as store:
        store.day_boundary(writer="test", session_id="reachy")
        api = mount_console(app, store=store, token=TOKEN,
                            mint_crops_dir=tmp_path / "mints",
                            serve_static=False, seed_knobs=False)
        assert api is not None
        app.state.console = api
        with TestClient(app) as client:
            yield client, store, tmp_path / "mints"


def _vector(i: int) -> np.ndarray:
    v = np.zeros(512, dtype=np.float32)
    v[i] = 1.0
    return v


def _see(store: Store, pid: str, axis: int) -> None:
    """Perception's own save of one anonymous person with a one-slot bank."""
    ledger = AnonLedger()
    ledger.persons[pid] = Person(
        pid=pid, first_seen=NOW - 60.0, last_seen=NOW,
        prototypes=[Prototype(bucket=(0, 0, 0), vector=_vector(axis), ts=NOW, quality=None)])
    LedgerStore(store, wall=lambda: NOW).save(ledger, NOW)


def _crop(root: Path, pid: str) -> None:
    crops = mc.MintCrops(root)
    frame = np.full((1080, 1920, 3), 90, dtype=np.uint8)
    assert crops.capture(pid, frame, (820, 380, 1020, 640), meta={"bearing_deg": 4.0})
    assert crops.flush()
    crops.close()


def _gallery(client: Any) -> dict[str, Any]:
    r = client.get("/api/perception/gallery", headers=auth())
    assert r.status_code == 200, r.text
    return r.json()


def test_the_gallery_keeps_pictures_only_of_people_it_cannot_name(rig) -> None:
    client, store, mints = rig
    _see(store, "aa11bb", 1)
    _crop(mints, "aa11bb")
    _see(store, "cc22dd", 2)                     # seen, no crop on disk
    _see(store, "ee33ff", 3)
    enrolment.write_enrolment(store, name="Ryan", pid="ee33ff", anon="anon:ee33ff")
    # A phantom bank task 35's repair retired. Its only writer is the one-off
    # `bench/35/gx10-1/repair_one_bank.py:445-447`, which a test must not
    # import (CLAUDE.md: a bench file a test imports is a live dependency), so
    # this is that write, verbatim: the bank cleared, the row kept, the reason.
    _see(store, "ff44aa", 4)
    store._conn.execute("DELETE FROM face_prototypes WHERE person_key = ?", ("anon:ff44aa",))
    store.set("entities", "anon:ff44aa",
              {"kind": "person", "retired_reason": "phantom_bank_2026-09-13"},
              writer="bench.35.repair_one_bank")

    body = _gallery(client)
    named = {p["name"]: p for p in body["named"]}
    unnamed = {p["pid"]: p for p in body["unnamed"]}
    assert set(named) == {"Ryan"} and named["Ryan"]["enrolled_by"] == "conversation"
    assert "crop" not in named["Ryan"], "a named person must never be offered a picture"
    # Not the merged half of Ryan (`people` drops it) and not the retired
    # phantom: neither is somebody a name could be given to.
    assert set(unnamed) == {"aa11bb", "cc22dd"}, sorted(unnamed)
    assert unnamed["aa11bb"]["crop"] is True
    assert unnamed["cc22dd"]["crop"] is False
    assert body["unnamed_total"] == 2 and "drops it" in body["rule"]


def test_the_console_names_a_stranger_through_the_tools_own_writer(rig) -> None:
    client, store, mints = rig
    _see(store, "aa11bb", 1)
    _crop(mints, "aa11bb")
    assert client.get("/api/perception/mint-crop?pid=aa11bb",
                      headers=auth()).status_code == 200

    r = client.post("/api/perception/enroll", headers=auth(),
                    json={"pid": "aa11bb", "name": "  Sam  Jones "})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["entity_key"] == "id:Sam Jones" and out["merged_from"] == "anon:aa11bb"
    assert out["enrolled_by"] == "console"

    row = store.get("entities", "id:Sam Jones")
    assert (row["label"], row["enrolled_by"], row["face_person_id"]) == (
        "Sam Jones", "console", "aa11bb")
    tomb = store.get("entities", "anon:aa11bb")
    assert tomb["label"] in (None, "") and tomb["merged_into"] == "id:Sam Jones"
    # The second end of the picture rule: the crop is now a named person's.
    assert client.get("/api/perception/mint-crop?pid=aa11bb",
                      headers=auth()).status_code == 403
    body = _gallery(client)
    assert [p["name"] for p in body["named"]] == ["Sam Jones"]
    assert body["unnamed"] == []
    led = [r["json"] for r in store.query("ledger", where={"source": "console"},
                                          order="id asc", limit=50)]
    enrol = [j for j in led if j.get("event") == "enroll"]
    assert len(enrol) == 1 and enrol[0]["pid"] == "aa11bb" and enrol[0]["insisted"] is False


@pytest.mark.parametrize(("payload", "status"), [
    ({"pid": "aa11bb", "name": ""}, 422),
    ({"pid": "aa11bb", "name": "Robert'); DROP"}, 422),         # the shape rule
    ({"pid": "aa11bb", "name": "anon"}, 422),                   # always refused
    ({"pid": "../etc", "name": "Sam"}, 422),
    ({"pid": "ffffff", "name": "Sam"}, 404),                    # nobody seen
    ({"pid": "aa11bb", "name": "Reachy"}, 409),                 # insistable, not insisted
])
def test_a_refused_enrolment_writes_nothing(rig, payload, status) -> None:
    client, store, _mints = rig
    _see(store, "aa11bb", 1)
    before = store.get("entities", "anon:aa11bb")
    r = client.post("/api/perception/enroll", headers=auth(), json=payload)
    assert r.status_code == status, r.text
    assert store.get("entities", "anon:aa11bb") == before
    assert not [row for row in store.query("entities", limit=50)
                if str(row.get("key", "")).startswith("id:")]


def test_a_robot_name_is_taken_only_when_insisted_on(rig) -> None:
    client, store, _mints = rig
    _see(store, "aa11bb", 1)
    refused = client.post("/api/perception/enroll", headers=auth(),
                          json={"pid": "aa11bb", "name": "Reachy"}).json()
    assert refused["error"]["detail"]["insistable"] is True
    r = client.post("/api/perception/enroll", headers=auth(),
                    json={"pid": "aa11bb", "name": "Reachy", "insist": True})
    assert r.status_code == 200 and store.get("entities", "id:Reachy")["enrolled_by"] == "console"


def test_a_named_person_cannot_be_named_again_and_the_token_is_required(rig) -> None:
    client, store, _mints = rig
    _see(store, "aa11bb", 1)
    assert client.post("/api/perception/enroll",
                       json={"pid": "aa11bb", "name": "Sam"}).status_code == 401
    assert client.get("/api/perception/gallery").status_code == 401
    assert client.post("/api/perception/enroll", headers=auth(),
                       json={"pid": "aa11bb", "name": "Sam"}).status_code == 200
    again = client.post("/api/perception/enroll", headers=auth(),
                        json={"pid": "aa11bb", "name": "Pat"})
    assert again.status_code == 409
    assert store.get("entities", "id:Sam")["label"] == "Sam"
    assert store.get("entities", "id:Pat") is None


def test_a_retired_row_is_not_a_person_to_name(rig) -> None:
    """Task 124. Results 116 said the route refused a retired row; it did not.
    The row is written exactly as task 35's repair wrote it (see the gallery
    test above for why that write is mirrored, not imported)."""
    client, store, _mints = rig
    _see(store, "ff44aa", 4)
    store._conn.execute("DELETE FROM face_prototypes WHERE person_key = ?", ("anon:ff44aa",))
    store.set("entities", "anon:ff44aa",
              {"kind": "person", "retired_reason": "phantom_bank_2026-09-13"},
              writer="bench.35.repair_one_bank")
    r = client.post("/api/perception/enroll", headers=auth(),
                    json={"pid": "ff44aa", "name": "Sam"})
    assert r.status_code == 409 and "retired" in r.json()["error"]["message"]
    assert store.get("entities", "id:Sam") is None


def test_a_name_the_robot_already_knows_is_not_given_to_another_face(rig) -> None:
    """Task 124. `write_enrolment` sets `id:<name>.face_person_id` to the NEW
    pid, and perception links a name to one pid, so naming a stranger with a
    known person's name orphaned that person's bank in one click."""
    client, store, _mints = rig
    _see(store, "aa11bb", 1)
    _see(store, "cc22dd", 2)
    enrolment.write_enrolment(store, name="Ryan", pid="cc22dd", anon="anon:cc22dd")
    # The exact spelling, and another case of it: `named_key` keeps case, so a
    # lower-case "ryan" would otherwise be a second person under one name.
    for typed in ("Ryan", "ryan"):
        r = client.post("/api/perception/enroll", headers=auth(),
                        json={"pid": "aa11bb", "name": typed})
        assert r.status_code == 409, (typed, r.text)
        assert r.json()["error"]["detail"]["face_person_id"] == "cc22dd"
    assert store.get("entities", "id:ryan") is None
    assert store.get("entities", "id:Ryan")["face_person_id"] == "cc22dd"
    assert store.get("entities", "anon:aa11bb")["merged_into"] in (None, "")
