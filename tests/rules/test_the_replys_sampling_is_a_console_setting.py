"""The voice reply's sampling is a console setting (Ryan, 2026-11-30, through
planning: "let's try a lower temperature live on the robot. Or add a setting
and I can adjust it to experiment").

`PUT /api/turn/sampling` sets temperature, top_p, top_k and a presence penalty
for the VOICE REPLY. Every test drives the real halves: the console mounted
for real over a temporary store, and a real `RunEngine` whose request is
built and serialised by the gateway's own `_body`.

* a console value is on the NEXT request of the SAME engine: no restart;
* unset (never set, or cleared with null) is the `BRAIN_TURN_*` env default;
* a value outside its bounds is a 400 and changes nothing;
* each change is ONE ledger row carrying every field's old and new value;
* it applies where `BRAIN_TURN_*` applies, the inner voice's passes too, and
  says so; every other caller is shown read-only with its own sampling;
* the `turn_request` row records the sampling the request actually carried.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest
from brain.app import Config
from brain.console import EventBus, mount_console
from brain.gateway.gateway import _body
from brain.gateway.types import TierConfig
from brain.store import Store
from brain.turn.engine import RunEngine
from brain.turn.states import INNER_LIFE_TRIGGER, IV_PROPOSAL_TRIGGER
from brain.turn.turns import Run, Turn
from fastapi import FastAPI
from fastapi.testclient import TestClient

TOKEN = "console-token-for-the-sampling-tests"
#: The `knobs` rows the setting lives in, spelled here so a rename is a red
#: test (`brain.turn.sampling.CONSOLE_KNOBS` is the code's one spelling).
CONSOLE_KNOBS = {"temperature": "turn.temperature", "top_p": "turn.top_p",
                 "top_k": "turn.top_k", "presence_penalty": "turn.presence_penalty"}
TIER_A = TierConfig(base_url="http://127.0.0.1:9000", served_model_name="tier-a")
#: The live robot's env default since 02:00:55Z (planning's brief).
LIVE_ENV = {"BRAIN_TURN_TEMPERATURE": "0.7", "BRAIN_TURN_TOP_P": "0.95",
            "BRAIN_TURN_TOP_K": "20"}


@pytest.fixture
def store(tmp_path) -> Store:
    """A temporary store. NEVER the live one."""
    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


def _engine(store: Any = None, env: dict[str, str] | None = None) -> RunEngine:
    cfg = Config.from_env(LIVE_ENV if env is None else env)
    return RunEngine(store=store, gateway=object(), assembler=None,
                     thinking=False, sampling=cfg.turn_sampling)


def _console(store: Store, engine: Any, tmp_path) -> TestClient:
    app = FastAPI()
    static = tmp_path / "console"
    static.mkdir(parents=True, exist_ok=True)
    (static / "index.html").write_text("<h1>not built here</h1>", encoding="utf-8")
    api = mount_console(
        app, store=store, bus=EventBus(), token=TOKEN, session_id="reachy",
        static_dir=static, brain=SimpleNamespace(engine=engine),
    )
    assert api is not None
    return TestClient(app)


def _auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}


_SEQ = iter(range(1, 10_000))


def _wire(engine: RunEngine, **turn: Any) -> dict[str, Any]:
    """A NEW run's first request, serialised as the gateway sends it."""
    n = next(_SEQ)
    t = Turn(text="Is the kettle on?", session_id="s-sampling", **turn)
    run = Run(run_id=f"r-sampling-{n}", session_id="s-sampling", turn=t,
              generation=0, started_at=0.0)
    run.tool_specs = None
    return _body(TIER_A, engine._request_for(run), stream=True)


def _sampled(body: dict[str, Any]) -> dict[str, Any]:
    return {k: body[k] for k in ("temperature", "top_p", "top_k", "presence_penalty")
            if k in body}


def _ledger(store: Store) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", order="id asc")
            if (r.get("json") or {}).get("event") == "turn_sampling"]


# ----------------------------------------------------- without a restart


def test_a_console_value_is_on_the_next_request_without_a_restart(store, tmp_path):
    engine = _engine()
    client = _console(store, engine, tmp_path)
    assert _sampled(_wire(engine)) == {"temperature": 0.7, "top_p": 0.95, "top_k": 20}

    r = client.put("/api/turn/sampling", headers=_auth(),
                   json={"temperature": 0.5, "presence_penalty": 0.4})
    assert r.status_code == 200, r.text
    #: The SAME engine object: nothing was rebuilt or restarted.
    assert _sampled(_wire(engine)) == {"temperature": 0.5, "top_p": 0.95, "top_k": 20,
                                       "presence_penalty": 0.4}

    assert client.put("/api/turn/sampling", headers=_auth(),
                      json={"temperature": 0.9}).status_code == 200
    assert _wire(engine)["temperature"] == 0.9
    #: The stored row is the persistence: a brain mounted again on this store
    #: starts with the console's values over its own env default.
    again = _engine()
    _console(store, again, tmp_path)
    assert _sampled(_wire(again)) == {"temperature": 0.9, "top_p": 0.95, "top_k": 20,
                                      "presence_penalty": 0.4}


def test_a_reply_keeps_its_opening_sampling_for_its_bursts(store, tmp_path):
    engine = _engine()
    client = _console(store, engine, tmp_path)
    t = Turn(text="Is the kettle on?", session_id="s-sampling")
    run = Run(run_id="r-burst", session_id="s-sampling", turn=t, generation=0,
              started_at=0.0)
    run.tool_specs = None
    first = engine._request_for(run)
    assert client.put("/api/turn/sampling", headers=_auth(),
                      json={"temperature": 0.3}).status_code == 200
    burst = engine._burst_request(run, list(first.messages), "Yes, it is", 40)
    assert burst.temperature == first.temperature == 0.7
    assert _wire(engine)["temperature"] == 0.3, "the next reply reads the new value"


# ------------------------------------------------------- the env default


def test_unset_is_the_env_default_and_null_clears_back_to_it(store, tmp_path):
    engine = _engine()
    client = _console(store, engine, tmp_path)
    view = client.get("/api/turn/sampling", headers=_auth()).json()
    assert {f: v["source"] for f, v in view["reply"].items()} == {
        "temperature": "env", "top_p": "env", "top_k": "env",
        "presence_penalty": "unset"}
    assert view["in_use"] == {"temperature": 0.7, "top_p": 0.95, "top_k": 20}

    client.put("/api/turn/sampling", headers=_auth(), json={"temperature": 0.4, "top_k": 40})
    assert _sampled(_wire(engine)) == {"temperature": 0.4, "top_p": 0.95, "top_k": 40}
    r = client.put("/api/turn/sampling", headers=_auth(), json={"temperature": None})
    assert r.status_code == 200, r.text
    assert r.json()["reply"]["temperature"] == {
        **r.json()["reply"]["temperature"], "in_use": 0.7, "source": "env", "console": None}
    assert _sampled(_wire(engine)) == {"temperature": 0.7, "top_p": 0.95, "top_k": 40}
    #: With no env knob at all, a cleared field is not on the wire.
    bare = _engine(env={})
    _console(store, bare, tmp_path)
    assert _sampled(_wire(bare)) == {"top_k": 40}
    assert store.get("knobs", CONSOLE_KNOBS["temperature"])["value"] is None


# ------------------------------------------------------------- the bounds


@pytest.mark.parametrize("body", [
    {"temperature": 0.09}, {"temperature": 1.51}, {"temperature": "hot"},
    {"temperature": True}, {"top_p": 0}, {"top_p": 1.01}, {"top_p": -0.1},
    {"top_k": 0}, {"top_k": 2.5}, {"top_k": -1}, {"presence_penalty": -2.01},
    {"presence_penalty": 2.01}, {"min_p": 0.1}, {}, {"temperature": 0.5, "top_k": 0},
])
def test_a_value_outside_its_bounds_is_a_400_and_changes_nothing(store, tmp_path, body):
    engine = _engine()
    client = _console(store, engine, tmp_path)
    r = client.put("/api/turn/sampling", headers=_auth(), json=body)
    assert r.status_code == 400, r.text
    assert r.json()["error"]["code"] == 400
    assert _sampled(_wire(engine)) == {"temperature": 0.7, "top_p": 0.95, "top_k": 20}
    assert all(store.get("knobs", n) is None for n in CONSOLE_KNOBS.values())
    assert _ledger(store) == []


def test_a_non_finite_value_is_a_400(store, tmp_path):
    client = _console(store, _engine(), tmp_path)
    r = client.put("/api/turn/sampling", headers={**_auth(), "Content-Type": "application/json"},
                   content=b'{"temperature": NaN}')
    assert r.status_code == 400, r.text


@pytest.mark.parametrize("body", [
    {"temperature": 0.1}, {"temperature": 1.5}, {"top_p": 1.0}, {"top_p": 0.01},
    {"top_k": 1}, {"top_k": 20.0}, {"presence_penalty": -2}, {"presence_penalty": 2},
])
def test_the_edges_of_the_bounds_are_accepted(store, tmp_path, body):
    client = _console(store, _engine(), tmp_path)
    assert client.put("/api/turn/sampling", headers=_auth(), json=body).status_code == 200


def test_the_knob_route_hands_these_rows_to_the_same_validation(store, tmp_path):
    engine = _engine()
    client = _console(store, engine, tmp_path)
    client.put("/api/turn/sampling", headers=_auth(), json={"temperature": 0.6})
    name = CONSOLE_KNOBS["temperature"]
    assert client.put(f"/api/knobs/{name}", headers=_auth(),
                      json={"value": 1.6}).status_code == 400
    r = client.put(f"/api/knobs/{name}", headers=_auth(), json={"value": 0.8})
    assert r.status_code == 200, r.text
    assert _wire(engine)["temperature"] == 0.8
    listed = {k["key"]: k for k in client.get("/api/knobs", headers=_auth()).json()["knobs"]}
    assert listed[name]["live"] is True and listed[name]["value"] == 0.8


# ------------------------------------------------------------- the ledger


def test_each_change_is_one_ledger_row_with_old_and_new(store, tmp_path):
    client = _console(store, _engine(), tmp_path)
    client.put("/api/turn/sampling", headers=_auth(), json={"temperature": 0.5, "top_p": 0.8})
    client.put("/api/turn/sampling", headers=_auth(), json={"temperature": 0.6})
    client.put("/api/turn/sampling", headers=_auth(), json={"temperature": None})
    rows = _ledger(store)
    assert [r["changes"] for r in rows] == [
        {"temperature": {"old": None, "new": 0.5}, "top_p": {"old": None, "new": 0.8}},
        {"temperature": {"old": 0.5, "new": 0.6}},
        {"temperature": {"old": 0.6, "new": None}},
    ]
    assert rows[0]["in_use"] == {"temperature": 0.5, "top_p": 0.8, "top_k": 20}
    assert rows[2]["in_use"] == {"temperature": 0.7, "top_p": 0.8, "top_k": 20}
    assert all(r["env_default"] == {"temperature": 0.7, "top_p": 0.95, "top_k": 20}
               for r in rows)
    assert all(r["path"] == "/api/turn/sampling" for r in rows)


# --------------------------------------------- the others, read-only


@pytest.mark.parametrize("turn", [
    {}, {"trigger": INNER_LIFE_TRIGGER}, {"trigger": IV_PROPOSAL_TRIGGER, "read_only": True},
    {"pass_kind": "quiet_pressure"},
])
def test_it_applies_where_the_env_knob_applies_inner_passes_too(store, tmp_path, turn):
    """Planning's correction: the inner voice's passes are turns on the same
    engine and `BRAIN_TURN_*` already applies to them, so the console's value
    does too -- no split here, and the page says so in words."""
    engine = _engine()
    client = _console(store, engine, tmp_path)
    client.put("/api/turn/sampling", headers=_auth(),
               json={"temperature": 0.3, "presence_penalty": 1.0})
    assert _sampled(_wire(engine, **turn)) == {"temperature": 0.3, "top_p": 0.95,
                                               "top_k": 20, "presence_penalty": 1.0}
    words = client.get("/api/turn/sampling", headers=_auth()).json()["applies_to"]
    assert "the spoken reply AND the inner voice's passes" in words


def test_the_other_callers_are_shown_read_only_with_their_own_values(store, tmp_path):
    import importlib

    from brain.console.turn_sampling import OTHER_CALLERS
    from brain.turn.sampling import CONSOLE_KNOBS as CODE

    assert CODE == CONSOLE_KNOBS
    client = _console(store, _engine(), tmp_path)
    client.put("/api/turn/sampling", headers=_auth(), json={"temperature": 0.3})
    others = {o["name"]: o for o in
              client.get("/api/turn/sampling", headers=_auth()).json()["others"]}
    assert len(others) == len(OTHER_CALLERS)
    assert all(o["settable"] is False for o in others.values())
    for name, tier, path, attr, fallback, _note in OTHER_CALLERS:
        want = getattr(importlib.import_module(path), attr) if attr else fallback
        assert others[name]["tier"] == tier
        assert others[name]["sampling"] == ({} if want is None else {"temperature": want})
        if attr and hasattr(importlib.import_module(path), "TIER"):
            assert importlib.import_module(path).TIER == tier, name
    #: The values planning named, so a constant that moves is seen here.
    assert others["look"]["sampling"] == {"temperature": 0.2}
    assert others["subconscious (minute gist)"]["sampling"] == {"temperature": 0.3}
    assert others["taste verdict"]["sampling"] == {"temperature": 0.0}
    assert others["social interpret"]["sampling"] == {}
    assert others["nightly jobs"]["sampling"] == {}
    #: The console's 0.3 moved none of them.
    assert not [n for n, o in others.items() if o["sampling"].get("temperature") == 0.3
                and n not in ("subconscious (minute gist)", "mood appraiser")]


# ------------------------------------------------- the turn_request row


def test_the_turn_request_row_records_the_sampling_sent(store, tmp_path):
    engine = _engine(store=store)
    client = _console(store, engine, tmp_path)
    client.put("/api/turn/sampling", headers=_auth(),
               json={"temperature": 0.45, "presence_penalty": 0.5})
    sent = _wire(engine)
    rows = [r["json"] for r in store.query("ledger", order="id asc")
            if (r.get("json") or {}).get("event") == "turn_request"]
    assert rows, "no turn_request row was written"
    row = rows[-1]
    assert row["temperature"] == sent["temperature"] == 0.45
    assert row["sampling"] == {"top_p": 0.95, "top_k": 20, "presence_penalty": 0.5}
    assert json.dumps(row["sampling"], sort_keys=True) == json.dumps(
        {k: sent[k] for k in ("top_p", "top_k", "presence_penalty")}, sort_keys=True)
