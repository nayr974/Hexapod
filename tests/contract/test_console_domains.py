"""Task 112 B.3: the mind domains, the object list, and the run derivations.

The privacy rule governs the mind routes absolutely: a preoccupation, a
curiosity, an opinion are HIS WORDS. These routes carry lengths, stamps,
labels and counts and never the text — not truncated, not a preview, not the
first forty characters.
"""

from __future__ import annotations

from brain.console import domain_views

from tests.contract.test_console_api import auth

SECRET = "the thing he actually said and must never appear"


def test_a_mind_domain_carries_lengths_and_never_the_words(seeded):
    seeded.set("state", "mind.curiosity", {"json": {
        "ts": "2026-09-25T10:00:00Z",
        "items": [{"text": SECRET, "topic": "weather",
                   "ts": "2026-09-25T09:00:00Z"},
                  {"text": "another " + SECRET}]}}, writer="test")

    body = domain_views.mind_domain(seeded, "curiosity")
    assert body["n"] == 2
    blob = repr(body)
    assert SECRET not in blob, "the text reached the response"
    assert "actually said" not in blob, "nor any fragment of it"

    first = body["items"][0]
    assert first["chars"] == len(SECRET)
    assert first["words"] == len(SECRET.split())
    #: a short single-word label is the robot's vocabulary, not his prose
    assert first["topic"] == "weather"
    assert "text" not in first


def test_a_sentence_shaped_label_is_not_carried_either(seeded):
    """The label allowance is for enumerations, not for prose wearing a field
    name. Anything with a space or over 40 characters is not a label."""
    seeded.set("state", "mind.opinions", {"json": {
        "opinions": [{"text": "x",
                      "label": "this is a whole sentence of his"}]}}, writer="test")
    body = domain_views.mind_domain(seeded, "opinions")
    assert "label" not in body["items"][0]


def test_the_preoccupation_is_a_singleton_and_still_only_its_shape(seeded):
    seeded.set("state", "mind.preoccupation",
               {"json": {"text": SECRET, "ts": "2026-09-25T10:00:00Z"}}, writer="test")
    body = domain_views.mind_domain(seeded, "preoccupation")
    assert body["n"] == 1
    assert body["items"][0]["chars"] == len(SECRET)
    assert SECRET not in repr(body)


def test_an_empty_domain_says_why_rather_than_showing_zero(seeded):
    body = domain_views.mind_domain(seeded, "goals")
    assert body["n"] == 0
    assert "goals" in body["absent"]


def test_the_catalogue_counts_without_items(seeded):
    seeded.set("state", "mind.curiosity",
               {"json": {"items": [{"text": SECRET}]}}, writer="test")
    cat = domain_views.mind_domains(seeded)
    assert {d["domain"] for d in cat["domains"]} == set(domain_views.DOMAIN_NAMES)
    assert SECRET not in repr(cat)
    assert all("items" not in d for d in cat["domains"])


# ------------------------------------------------- objects


def test_the_robot_bearing_is_null_with_its_reason_not_invented(seeded):
    """`state.body_pose` has yaw and pitch and NO position, so a bearing from
    the robot is not derivable. A plausible-looking number here would be the
    worst kind of wrong: it would be plotted."""
    seeded.set("entities", "obj-1",
               {"kind": "object", "label": "mug", "x": 3.0, "y": 4.0,
                "frame": "map", "confidence": 0.9}, writer="test")
    seeded.set("state", "body_pose", {"json": {
        "yaw_deg": 12.0, "pitch_deg": 0.0,
        "ts": "2026-09-25T10:00:00Z"}}, writer="test")

    body = domain_views.objects(seeded)
    one = [o for o in body["objects"] if o["key"] == "obj-1"][0]

    assert one["robot_bearing_deg"] is None
    assert "objects[].robot_bearing_deg" in body["absent"]
    reason = body["absent"]["objects[].robot_bearing_deg"]
    assert "no position" in reason.lower()
    assert "object_bearing" in reason, "it names where a real bearing comes from"

    #: what IS derivable is carried, and named from the MAP ORIGIN
    assert one["map_range_m"] == 5.0                     # 3-4-5
    assert round(one["map_bearing_deg"]) == 53
    assert body["body_yaw_deg"] == 12.0


def test_an_object_without_a_pose_carries_nulls_not_zeros(seeded):
    seeded.set("entities", "obj-2", {"kind": "object", "label": "thing"},
               writer="test")
    one = [o for o in domain_views.objects(seeded)["objects"]
           if o["key"] == "obj-2"][0]
    assert one["map_bearing_deg"] is None and one["map_range_m"] is None


# ------------------------------------------------- run derivations


def test_runs_gain_trigger_and_was_silent_from_existing_rows(seeded):
    runs = list(seeded.query("runs", order="id desc", limit=10))
    out = domain_views.run_derivations(seeded, runs)
    assert out, "precondition: the seeded store has a run"
    for row in out:
        assert "trigger" in row and "was_silent" in row

    #: the seeded user turn is source=voice on run-1
    one = [r for r in out if r["run_id"] == "run-1"][0]
    assert one["trigger"] == "voice"
    assert one["was_silent"] is False


def test_a_silent_run_reads_silent_by_either_route(seeded):
    seeded.append("runs", {"run_id": "run-s", "session_id": "reachy",
                           "state": "SILENT"}, writer="test")
    seeded.append("turns", {"session_id": "reachy", "turn_seq": 9, "role": "user",
                            "text": "x", "source": "voice", "run_id": "run-q",
                            "speech_outcome": "silent"}, writer="test")
    seeded.append("runs", {"run_id": "run-q", "session_id": "reachy",
                           "state": "FINAL"}, writer="test")
    runs = list(seeded.query("runs", order="id desc", limit=20))
    out = {r["run_id"]: r for r in domain_views.run_derivations(seeded, runs)}
    assert out["run-s"]["was_silent"] is True, "by the run's own state"
    assert out["run-q"]["was_silent"] is True, "by the turn's speech_outcome"


def test_a_run_with_no_user_turn_has_trigger_null_not_unknown(seeded):
    seeded.append("runs", {"run_id": "run-none", "session_id": "reachy",
                           "state": "FINAL"}, writer="test")
    runs = list(seeded.query("runs", where={"run_id": "run-none"}, limit=2))
    out = domain_views.run_derivations(seeded, runs)
    assert out[0]["trigger"] is None


def test_the_derivation_is_one_query_for_the_whole_page(seeded):
    seen: list[str] = []
    real = seeded.query

    def counting(table, *a, **kw):
        seen.append(table)
        return real(table, *a, **kw)

    runs = list(real("runs", order="id desc", limit=10))
    seeded.query = counting            # type: ignore[method-assign]
    try:
        domain_views.run_derivations(seeded, runs)
    finally:
        seeded.query = real            # type: ignore[method-assign]
    assert seen == ["turns"], f"one query, not one per run: {seen}"


# ------------------------------------------------- the routes


def test_the_routes_answer_and_an_unknown_domain_is_404(client):
    assert client.get("/api/mind/domains", headers=auth()).status_code == 200
    assert client.get("/api/mind/domain/curiosity", headers=auth()).status_code == 200
    assert client.get("/api/perception/objects", headers=auth()).status_code == 200

    r = client.get("/api/mind/domain/nope", headers=auth())
    assert r.status_code == 404 and "whitelist" in repr(r.json())


def test_api_runs_now_carries_the_two_derived_fields(client):
    body = client.get("/api/runs", headers=auth()).json()
    assert body["runs"], "precondition"
    for row in body["runs"]:
        assert "trigger" in row and "was_silent" in row
