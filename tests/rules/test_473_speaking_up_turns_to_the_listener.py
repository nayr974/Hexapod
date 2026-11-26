"""Brief 473: speaking up, the robot turns to where its listener was last seen.

Decision 182 (Ryan, 2026-11-13: "when the robot talks unprompted, it doesn't
make an effort to look at me. It should always attempt to look in the
direction the person it is addressing was last seen if speaking up"). Every
line `perform._words` asks for is one no turn of his opened; before the words
run the head is claimed through the gaze relay (the one arbiter) with the
reason `addressing`: at his live face track when there is one, else at the
newest stored bearing for him whatever its age, and held through the line --
an explore or a look at a thing offered mid-line is refused -- until the
line's speech end. With no bearing ever stored the line is spoken as before
and the act row reads `look: none`.

The rig is the production chain: `perform.perform` -> `_words` ->
`Answerer.address` -> `GazeRelay.claim_head` -> `GazePolicyDriver`, with
`l4.words` replaced by a run that speaks and records where the head was
commanded at the moment the words were asked for.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import pathlib

import pytest
from brain.body import gaze_relay as relay_mod
from brain.body.gaze_policy import Explore, Follow, Glance, Orient
from brain.body.gaze_relay import GazeRelay
from brain.body.hub import Hub
from brain.social import l4, perform, rows
from brain.social.bid import Answerer
from brain.store import Store

from mind import agenda

WHO = "id:Ryan"
HIS_YAW = 30.0
SEEN_YAW = -42.0
#: The rig's clocks: the relay's and the answerer's monotonic, and the wall
#: every row is stamped from. Derived, never typed as a date.
T0 = 1000.0


class Clock:
    def __init__(self) -> None:
        self.t = T0

    def __call__(self) -> float:
        return self.t


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


@pytest.fixture()
def rig(tmp_path, store):
    clock = Clock()
    hub = Hub()
    hub.register("reachy", "robot")
    relay = GazeRelay(hub, session_id="reachy", path=tmp_path / "gaze.json",
                      clock=clock)
    relay.set_policy(Explore(), now=clock())
    #: The answerer's clock is monotonic in production and the relay's is
    #: wall: a different clock here, so a claim bounded on the wrong one reds.
    answerer = Answerer(store, None, hub=hub, relay=relay, session_id="reachy",
                        clock=lambda: 5.0)
    return relay, answerer, clock


@pytest.fixture()
def spoken(monkeypatch, rig):
    """`l4.words` replaced by a run that SPEAKS; each call records the head."""
    relay, _answerer, _clock = rig
    calls: list[dict] = []

    async def words(engine, store, **kw):
        calls.append({"policy": relay.policy.policy,
                      "claim": getattr(relay, "claim", None)})
        await asyncio.sleep(0)
        return {"admitted": True, "reason": "", "text": "A line of its own.",
                "run_id": f"run-473-{len(calls)}"}

    monkeypatch.setattr(l4, "words", words)
    return calls


def face(yaw: float = HIS_YAW, label: str = "Ryan") -> dict:
    return {"target": {"yaw_deg": yaw, "pitch_deg": 0.0}, "label": label,
            "who": f"id:{label}", "track_id": 1, "ttl_ms": 500}


def _decision(store, *, who: str | None = WHO, at: float) -> dict:
    item = agenda.Item(subject="the window", origin="becoming", target=None,
                       why="becoming")
    state = agenda.load(store, now=at)
    agenda.add(state, item, now=at)
    assert agenda.save(store, state)
    return {"act": True, "rung": rows.RUNG_WORDS, "agenda_id": item.ident(),
            "origin": "becoming", "subject": "the window", "why": "becoming",
            "who": who}


def _perform(store, answerer, decision, *, at: float) -> dict:
    return asyncio.run(perform.perform(decision, store=store, answerer=answerer,
                                       speech_enabled=True, now=at))


def _iso(at: float) -> str:
    return _dt.datetime.fromtimestamp(at, _dt.UTC).isoformat()


def _seed_last_seen(store, *, yaw_deg: float, age_s: float, at: float) -> None:
    """His durable person row, body frame, last seen `age_s` before `at`."""
    store.set("entities", WHO, {
        "kind": "person", "label": "Ryan", "last_seen": _iso(at - age_s),
        "yaw": 0.3, "frame": "head_camera", "confidence": 1.0, "source": "head",
        "body_yaw_deg": yaw_deg, "yaw_frame": "body", "head_yaw_deg": 10.0,
        "pose_age_s": 0.1}, writer="perception.persons")


def _wall_now() -> float:
    import time

    return time.time()


# ============================================================ the three looks


def test_WITH_HIS_LIVE_TRACK_THE_LOOK_IS_COMMANDED_BEFORE_THE_FIRST_WORD(
        store, rig, spoken):
    relay, answerer, clock = rig
    relay.policy.on_frame(face(), clock())        # his face, seen under explore
    assert relay.face_live(WHO, now=clock()) is True
    at = _wall_now()

    out = _perform(store, answerer, _decision(store, at=at), at=at)

    assert out["performed"] is True and len(spoken) == 1, out
    asked = spoken[0]
    assert asked["policy"] == Follow(WHO), "the head was not on him before the words"
    assert asked["claim"] is not None and asked["claim"].reason == "addressing"
    assert asked["claim"].who == WHO
    act = out["act"]
    assert act["look"] == rows.ADDRESS_LOOK_LIVE
    assert act["look_bearing_deg"] == pytest.approx(HIS_YAW)
    assert set(act) == rows.ACT_KEYS


def test_WITH_NO_LIVE_TRACK_THE_LOOK_GOES_TO_THE_LAST_STORED_BEARING(
        store, rig, spoken):
    """Days old, and still the bearing: no freshness window (decision 83)."""
    relay, answerer, clock = rig
    at = _wall_now()
    _seed_last_seen(store, yaw_deg=SEEN_YAW, age_s=3 * 86400.0, at=at)
    assert relay.face_live(WHO, now=clock()) is False

    out = _perform(store, answerer, _decision(store, at=at), at=at)

    assert out["performed"] is True and len(spoken) == 1, out
    policy = spoken[0]["policy"]
    assert isinstance(policy, Orient), policy
    assert policy.yaw_deg == pytest.approx(SEEN_YAW)
    assert relay.policy.previous == Follow(WHO), "his face, when it comes, is followed"
    assert out["act"]["look"] == rows.ADDRESS_LOOK_LAST_SEEN
    assert out["act"]["look_bearing_deg"] == pytest.approx(SEEN_YAW)
    # the head is driven there by the arbiter's own synthetic target
    clock.t += 5.0
    pushed = relay.policy.tick(clock())
    assert pushed is not None and pushed["target"]["yaw_deg"] < 0.0


def test_WITH_NEITHER_THE_LINE_IS_SPOKEN_AND_THE_ROW_READS_LOOK_NONE(
        store, rig, spoken):
    relay, answerer, clock = rig
    at = _wall_now()

    out = _perform(store, answerer, _decision(store, at=at), at=at)

    assert out["performed"] is True and len(spoken) == 1, out
    assert spoken[0]["claim"] is None
    assert spoken[0]["policy"] == Explore(), "the head was moved toward an absence"
    assert out["act"]["look"] == rows.ADDRESS_LOOK_NONE
    assert out["act"]["look_bearing_deg"] is None
    ledger = [r["json"] for r in store.query("ledger", {"source": rows.SOURCE})
              if (r.get("json") or {}).get("event") == rows.ACT]
    assert ledger and ledger[-1]["look"] == rows.ADDRESS_LOOK_NONE


# ============================================================ held through the line


def test_AN_EXPLORE_OR_A_LOOK_AT_A_THING_OFFERED_MID_LINE_IS_REFUSED(
        store, rig, spoken):
    relay, answerer, clock = rig
    relay.policy.on_frame(face(), clock())
    at = _wall_now()
    out = _perform(store, answerer, _decision(store, at=at), at=at)
    assert out["performed"] is True
    run_id = out["words"]["run_id"]

    clock.t += 2.0                               # the line is being spoken
    assert relay.set_policy(Explore(), now=clock()) is False
    thing = Glance(who=None, dwell_s=2.5, label="shelf", yaw_deg=-60.0)
    assert relay.set_policy(thing, now=clock()) is False
    assert relay.set_policy(Follow("id:Someone"), now=clock()) is False
    assert relay.policy.policy == Follow(WHO)
    assert relay.counters.claim_refused == 3
    # no look-aside begins under the claim
    assert relay.policy.claimed_until is not None
    # a new voice onset still wins
    assert relay.set_policy(Orient(yaw_deg=80.0), now=clock()) is True

    # the line's speech end releases the claim; explore is the room's again
    answerer.note_speech_end(run_id, reason="reply_drained")
    assert relay.claim is None and relay.policy.claimed_until is None
    assert relay.set_policy(Explore(), now=clock()) is True


def test_A_LINE_THAT_SPEAKS_NOTHING_HOLDS_NO_LOOK(store, rig, monkeypatch):
    relay, answerer, clock = rig
    relay.policy.on_frame(face(), clock())

    async def silent(engine, store, **kw):
        assert relay.claim is not None, "the look comes before the words run"
        return {"admitted": True, "reason": "stay_silent", "run_id": "run-quiet"}

    monkeypatch.setattr(l4, "words", silent)
    at = _wall_now()
    out = _perform(store, answerer, _decision(store, at=at), at=at)
    assert out["performed"] is False
    assert relay.claim is None, "a silent run left the head claimed"
    assert relay.set_policy(Explore(), now=clock()) is True


def test_THE_CLAIM_FADES_WHEN_NO_SPEECH_END_ARRIVES(store, rig, spoken):
    """BRIEF 493: no flat bound -- the speaking row's ceiling is the claim's
    half-life, and the room's explore (want 0.25) takes the head once two
    half-lives have faded it, not at one."""
    from brain.speaking_state import CEILING_S

    relay, answerer, clock = rig
    relay.policy.on_frame(face(), clock())
    at = _wall_now()
    _perform(store, answerer, _decision(store, at=at), at=at)
    clock.t += CEILING_S + 1.0
    assert relay.set_policy(Explore(), now=clock()) is False
    clock.t += CEILING_S
    assert relay.set_policy(Explore(), now=clock()) is True
    assert relay.counters.claim_expired == 1


def test_A_DECISION_NAMING_NOBODY_ADDRESSES_THE_ONE_PERSON_PRESENT(store, rig, spoken):
    relay, answerer, clock = rig
    relay.policy.on_frame(face(), clock())
    at = _wall_now()
    out = asyncio.run(perform.perform(_decision(store, who=None, at=at), store=store,
                                      answerer=answerer, speech_enabled=True,
                                      present=(WHO,), now=at))
    assert out["act"]["look"] == rows.ADDRESS_LOOK_LIVE
    assert spoken[0]["policy"] == Follow(WHO)


# ============================================================ a reply is not changed


def test_A_REPLY_TO_A_TURN_COMMANDS_NO_SUCH_LOOK(store, rig, spoken):
    """The addressing claim has ONE production door, `perform._words`, which no
    turn of his reaches: a reply is the turn engine's, through the gateway, and
    neither names the claim. The spoken-up line claims and its speech end
    releases; nothing on a reply's path can claim at all."""
    relay, answerer, clock = rig
    relay.policy.on_frame(face(), clock())
    at = _wall_now()
    out = _perform(store, answerer, _decision(store, at=at), at=at)
    assert out["act"]["look"] == rows.ADDRESS_LOOK_LIVE, "the spoken-up line looks"
    answerer.note_speech_end(out["words"]["run_id"], reason="reply_drained")
    assert relay.claim is None and relay.counters.claims == 1

    src = pathlib.Path(perform.__file__).resolve().parents[1]

    def having(needle: str) -> list[str]:
        return sorted(str(p.relative_to(src)) for p in src.rglob("*.py")
                      if needle in p.read_text())

    #: BRIEF 652 (decision 254): `Brain._look_back` is the second door. When
    #: his turn arrives while the head is turned away from his last bearing,
    #: the gaze goes back there to check; it is not a reply's look, and the
    #: turn engine and the gateways below still name no claim.
    assert having("claim_head(") == ["app.py", "body/gaze_relay.py", "social/bid.py"]
    assert having("answerer.address(") == ["social/perform.py"]
    for part in ("turn", "gateway_voice", "gateway"):
        for p in ((src / part).rglob("*.py") if (src / part).exists() else ()):
            text = p.read_text()
            assert "claim_head" not in text and ".address(" not in text, p


def test_THE_CLAIM_REASONS_ARE_ONE(store):
    assert relay_mod.CLAIM_REASONS == frozenset({"addressing"})
    assert rows.ADDRESS_LOOKS == ("live", "last_seen", "none")
