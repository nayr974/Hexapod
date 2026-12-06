"""Task 112 B.3: the mind domains, the object list, and the run derivations.

**262 AND ITS AMENDMENT REVERSED THIS FILE'S PREMISE.** The header read
"The privacy rule governs the mind routes absolutely ... these routes carry
lengths, stamps, labels and counts and never the text". They carry the text
now, Ryan having asked for it (decision 107), and the lengths stay beside it
because a length is what a results file quotes by default.

The amendment reversed a second thing these arms had wrong: their fixtures
spelled `text`, which is a name NO mind writer uses for these rows. A
reader's fixture agreeing with the reader is why the console showed him an
empty sentence for a year. The arms below now seed each domain's OWN field —
`concern`, `summary`, `do`, `verdict` — and
`tests/contract/test_console_domain_sentences.py` builds them by calling the
writers outright.
"""

from __future__ import annotations

from brain.console import domain_views

from tests.contract.test_console_api import auth

from . import test_console_api as _console_api

#: 838: THIS MODULE OWNS THE CONSOLE FIXTURES IT USES. A module-level fixture is
#: bound to its module; `tests/contract/conftest.py`'s re-exports were bound to a
#: Dir node that a root-level `tests/` path in the same run replaces, and then
#: they were "not found" (tests/test_838_collection_order_owns_its_fixtures.py).
store = _console_api.store
seeded = _console_api.seeded
hub = _console_api.hub
systemctl = _console_api.systemctl
app = _console_api.app
client = _console_api.client

#: 262 RENAMED THIS AND REVERSED WHAT IT PINS. It was
#: `SECRET = "the thing he actually said and must never appear"`, and three
#: arms below asserted it never reached a response. Ryan, 2026-10-23, asked
#: directly: "the console may list my curiosities and the other items. This
#: is a personal hobby project for myself and only I have access to the
#: console". So these routes carry it and the arms assert that they do.
#:
#: Synthetic, as a fixture must be: it is not and never was anything he said.
HIS_WORDS = "the thing he actually said, which the console now shows him"


def test_262_A_MIND_DOMAIN_CARRIES_THE_WORDS_AND_THEIR_LENGTHS(seeded):
    """**262 REVERSED THIS ARM**, which was
    `test_a_mind_domain_carries_lengths_and_never_the_words` and asserted
    `SECRET not in repr(body)`. The page built on it told Ryan that "a
    console that could show them would be a console that had them"; it had
    them, and he asked for them.

    The lengths STAY and are asserted beside the text, because they are what
    a results file or a log line quotes by default -- a route that stopped
    carrying them would push a reader toward quoting the sentence.

    **262's AMENDMENT MOVED ITS SUBJECT, and the old fixture was a shape the
    store never had.** It seeded `mind.curiosity` with an `items` LIST --
    which that row has never carried, as the spec's own `needs` line said at
    the time -- so this arm passed over a payload no writer produces.
    Curiosity is served by the `curiosity.%` prefix scan now, so the rows
    are armed through `residents.arm_curiosity` and the assertions are
    unchanged.
    """
    from mind.residents import arm_curiosity

    for i, said in enumerate((HIS_WORDS, "another " + HIS_WORDS)):
        arm_curiosity(seeded, now=1_790_000_000.0 + i, faculty="loom", kind="loom",
                      arm_id=f"loom-{i}", question=said,
                      watch_terms=(), refractory_s=60.0)

    body = domain_views.mind_domain(seeded, "curiosity")
    assert body["n"] == 2

    shown = {it["text"] for it in body["items"]}
    assert HIS_WORDS in shown, "the words did not reach the response"
    first = next(it for it in body["items"] if it["text"] == HIS_WORDS)
    assert first["chars"] == len(HIS_WORDS)
    assert first["words"] == len(HIS_WORDS.split())
    #: and the sentence came out of the writer's own field name
    assert first["says_field"] == "question"


def test_a_sentence_shaped_label_is_not_carried_either(seeded):
    """The label allowance is for enumerations, not for prose wearing a field
    name. Anything with a space or over 40 characters is not a label."""
    seeded.set("state", "mind.opinions", {"json": {
        "opinions": [{"text": "x",
                      "label": "this is a whole sentence of his"}]}}, writer="test")
    body = domain_views.mind_domain(seeded, "opinions")
    assert "label" not in body["items"][0]


def test_preoccupation_reads_the_writers_concerns_list(seeded):
    """TASK 112 B.5. This was `..._is_a_singleton_and_still_only_its_shape` and
    seeded `{"text": ...}` -- the shape the READER had invented.

    `mind/preoccupation.py:169` writes `concerns`, a LIST, and the map sent the
    reader down its singleton branch to `body["text"]`, so the page reported
    `n: 0` for ever while the row beside it held every concern. Built by calling
    the writer's own `write_state` with its own `STATE` constant.
    """
    from mind.preoccupation import STATE
    from mind.residents import write_state

    write_state(seeded, STATE,
                #: `concern`, NOT `text`: `preoccupation.py:480` writes the
                #: sentence under its own name and this fixture used to
                #: disagree with its writer.
                {"concerns": [{"concern": HIS_WORDS, "strength": 0.8,
                               "born": 1_790_000_000.0}],
                 "ts": "2026-09-25T10:00:00Z"},
                writer="test-b5")

    body = domain_views.mind_domain(seeded, "preoccupation")
    #: 269 step 4: `n` on a row-served domain was the PAGE and is gone;
    #: read at the full limit the three agree, and `total` is the name.
    assert (body["total"], body["returned"]) == (1, 1)
    #: 262: the words AND the length, which is the pair this route now carries.
    assert body["items"][0]["text"] == HIS_WORDS
    assert body["items"][0]["chars"] == len(HIS_WORDS)


def test_a_dict_keyed_by_id_is_a_collection_too(seeded):
    """`mind.opinions` and `mind.belief`'s `conjectures` are DICTS keyed by id
    (`becoming.py:1352`, `belief.py:115`), and the reader accepted only a list --
    so it recorded "carries no list" about a row carrying every item it asked
    for. The keys are ids and are never returned."""
    from mind.belief import STATE
    from mind.residents import write_state

    write_state(seeded, STATE,
                #: BRIEF 713: the beliefs, a dict keyed by belief.
                {"beliefs": {"cell-a": {"situation": {"band": "evening"},
                                        "outcome": "talk", "words": HIS_WORDS},
                             "cell-b": {"situation": {"band": "night"},
                                        "outcome": "quiet"}},
                 "ts": "2026-09-25T10:00:00Z"},
                writer="test-b5")

    body = domain_views.mind_domain(seeded, "belief")
    assert (body["total"], body["returned"]) == (2, 2)
    assert "belief.beliefs" not in body["absent"]
    assert "in the evening THEN we talk" in repr(body), "262: the words reach the response"
    #: **REVERSED BY THE 262 AMENDMENT.** This read `"cell-a" not in
    #: repr(body), "the keys are ids and stay out"`. The key is carried now:
    #: a belief cell's key names its bucket and event, it IS the sentence
    #: until the conjecture graduates (`mind.belief.cell_sentence`), and the
    #: reason it was withheld was a privacy reading decision 107 withdrew.
    assert body["items"][0]["item_key"] == "cell-a"


def test_an_empty_domain_says_why_rather_than_showing_zero(seeded):
    #: `goals` was this test's domain and was GONE (task 112 B.5): nothing wrote
    #: `mind.goals`, so a whitelisted name for it implied a writer that did not
    #: exist. It is back with its writer in task 324 and is NOT used here again:
    #: the arm needs a domain with no row in this fixture, and `belief` is one.
    body = domain_views.mind_domain(seeded, "belief")
    #: 269 step 4, and this arm's own name finally holds: a domain whose
    #: row does not exist carries NO container, so its population is
    #: unknown rather than zero. It used to answer 0 here -- the very
    #: "showing zero" the test is named against.
    assert body["total"] is None and body["returned"] == 0
    assert "belief" in body["absent"]


def test_the_catalogue_counts_without_items(seeded):
    seeded.set("state", "mind.curiosity",
               {"json": {"items": [{"text": HIS_WORDS}]}}, writer="test")
    cat = domain_views.mind_domains(seeded)
    assert {d["domain"] for d in cat["domains"]} == set(domain_views.DOMAIN_NAMES)
    #: STILL ABSENT HERE, and 262 does not change it: the CATALOGUE is a list
    #: of domains and their counts, and it carries no items at all. The text
    #: is one route down, in `mind_domain`, which is where he opens a domain.
    assert HIS_WORDS not in repr(cat)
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


def test_702d_the_objects_page_is_the_room_now_first(seeded):
    """BRIEF 702d. The route sliced the store's own order (oldest written
    first), so 50 of 5,000 led with an 80-day-old keyboard. What is in view
    leads, then the newest seen; the oldest is what the limit cuts."""
    import datetime as dt

    now = dt.datetime.now(dt.UTC).timestamp()
    at = lambda age: dt.datetime.fromtimestamp(now - age, dt.UTC).isoformat()  # noqa: E731
    seeded.set("entities", "obj:ancient", {"kind": "object", "label": "keyboard",
               "last_seen": at(80 * 86400)}, writer="test")
    seeded.set("entities", "obj:inview", {"kind": "object", "label": "cup",
               "last_seen": at(600)}, writer="test")
    seeded.set("entities", "obj:fresh", {"kind": "object", "label": "lamp",
               "last_seen": at(5)}, writer="test")
    seeded.set("state", "room_now", {"json": {"objects": [{"key": "obj:inview"}]}},
               writer="test")

    body = domain_views.objects(seeded, now=now, limit=2)
    keys = [o["key"] for o in body["objects"]]
    assert keys == ["obj:inview", "obj:fresh"]
    assert [o["in_view"] for o in body["objects"]] == [True, False]
    assert body["truncated"] == "limit"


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


def test_each_run_carries_what_became_of_its_speculative_start(seeded):
    """BRIEF 672's console mark (rides slice 7). The `commit_to_submit` row's
    `speculation` field is the only record of the speculative start per run:
    adopted with its lead and the ms it saved, or aborted with its cause.
    `/api/runs` carries it per run; null when no row or none to claim."""
    from brain.turn.rows import COMMIT_TO_SUBMIT_EVENT

    for rid in ("run-a", "run-b", "run-n"):
        seeded.append("runs", {"run_id": rid, "session_id": "reachy",
                               "state": "FINAL"}, writer="test")
    for rid, spec in (
            ("run-a", {"outcome": "adopted", "lead_ms": 310, "saved_ms": 240,
                       "first_delta_before_submit": False}),
            ("run-b", {"outcome": "aborted", "cause": "more_speech"}),
            ("run-n", None)):
        seeded.append("ledger", {"source": "gateway", "json": {
            "event": COMMIT_TO_SUBMIT_EVENT, "run_id": rid, "session_id": "reachy",
            "source": "voice", "ms": 12, "speculation": spec}}, writer="test")
    runs = list(seeded.query("runs", order="id desc", limit=20))
    out = {r["run_id"]: r for r in domain_views.run_derivations(seeded, runs)}
    assert out["run-a"]["speculation"] == {
        "outcome": "adopted", "lead_ms": 310, "saved_ms": 240}
    assert out["run-b"]["speculation"] == {"outcome": "aborted", "cause": "more_speech"}
    assert out["run-n"]["speculation"] is None, "there was none to claim"
    assert out["run-1"]["speculation"] is None, "no commit_to_submit row"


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
    #: BRIEF 670 (4): and one read of the two honesty events, for the page;
    #: 672's `commit_to_submit` rides the same read. BRIEF 798b (7): one
    #: seek per EVENT, a fixed count for the page (an `event IN` list walks
    #: the gateway source on the live plan), never one per run.
    events = len(domain_views.HONESTY_EVENTS) + 1
    assert seen == ["turns"] + ["ledger"] * events, (
        f"one query per table and event, not one per run: {seen}")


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


def test_a_domain_needing_a_capability_IS_NOW_SERVED_BY_IT(seeded):
    """**THE CAPABILITY ARRIVED, SO THE ARM ASSERTS THE OPPOSITE.**

    This read: `curiosity` and `reverie` "both need a state-prefix scan THIS
    route does not have", and pinned that each said `not served yet: needs
    ...`. Task 112 C.6 wrote that sentence, 262 built the scan it named, and
    262's amendment wired both pages to it -- so a route still saying "not
    served yet" would be the published-claim fault the amendment exists to
    remove, in the one place that had been honest about it.

    What is kept from the old arm is its real subject: an empty `items` list
    must never read as a measurement of nothing. It now reads as the scan's
    own count, which is a measurement of something.
    """
    from mind.residents import arm_curiosity
    from mind.reverie import REVERIE

    for name in ("curiosity", "reverie"):
        body = domain_views.mind_domain(seeded, name)
        assert body["n"] == 0
        assert not body["absent"].get(f"{name}.items"), body["absent"]
        #: the empty page says WHAT IT SCANNED rather than nothing at all
        assert body["scan"]["scanned"] == 0
        assert body["scan"]["prefix"], body["scan"]

    arm_curiosity(seeded, now=1_790_000_000.0, faculty="reverie", kind="reverie",
                  arm_id=f"{REVERIE.prefix}a1", question="what the quiet was for",
                  watch_terms=(), refractory_s=60.0)

    assert domain_views.mind_domain(seeded, "reverie")["n"] == 1
    #: and the wider scan takes it too, because a reverie arm IS a curiosity
    assert domain_views.mind_domain(seeded, "curiosity")["n"] == 1


def test_GOALS_and_INTERESTS_are_whitelisted_because_each_has_a_writer(seeded):
    """A whitelisted name that can never fill is worse than a 404: the 404 names
    what exists, an empty page implies a writer.

    **TASK 324 SPLIT THIS PAIR, AND BRIEF 649 SLICE 6 CLOSED IT.** It was
    `test_goals_and_interests_are_not_whitelisted_at_all`, on the premise that
    "nothing writes `mind.goals` or `mind.interests`": true of both when task
    112 B.5 removed them together. `mind/goals.py` then wrote the first (task
    324), and this arm held `interests` out on `becoming`'s gap text ("no
    interests engine in this slice"), which is the opinions pass speaking of
    an exemption it does not run and was never a statement about the row.
    Brief 450 built the engine: `mind/interests.py` is registered and its one
    write path writes `state.mind.interests`. The discriminator was always
    "does a faculty write the key", and it is asserted for both.
    """
    from mind import faculties
    from mind import goals as goals_engine
    from mind import interests as interests_engine

    assert "goals" in domain_views.MIND_DOMAINS
    assert domain_views.MIND_DOMAINS["goals"]["key"] == goals_engine.STATE
    assert goals_engine.WRITER == "mind.goals"
    #: THE WRITER IS THE REASON, and it is run rather than assumed: `touch`
    #: and `save` put the row there, under the faculty's own writer name.
    assert "interests" in domain_views.MIND_DOMAINS
    assert "interests" in domain_views.DOMAIN_NAMES
    assert domain_views.MIND_DOMAINS["interests"]["key"] == interests_engine.STATE
    assert "interests" in faculties.ENGINE_MODULES
    state = interests_engine.load(seeded)
    interests_engine.touch(state, "bird song", source=interests_engine.SOURCE_CURIOSITY,
                           ref="row:1", now=1_790_000_000.0)
    interests_engine.save(seeded, state, now=1_790_000_000.0)
    assert seeded.get("state", interests_engine.STATE)["writer"] == interests_engine.WRITER
    assert domain_views.mind_domain(seeded, "interests")["total"] == 1


# ------------------------------------------- task 112 C.5: the rhythm grid


def _folded_baseline(days=3):
    """A baseline built by CALLING THE WRITER, not by writing a dict.

    `mind.rhythm.day_cells` counts a day's samples into coarse cells and
    `fold_day` folds them into the baseline, and those two are what this route
    reads. A hand-written `cells_coarse` would agree with a reader that had the
    field names wrong, which is the whole reason this fixture goes the long way
    round.
    """
    import datetime as dt

    from mind import rhythm

    baseline = rhythm.empty_baseline()
    seen: set[str] = set()
    # 2026-09-21 is a Monday, so three days gives `wkdy` cells only -- and
    # that asymmetry is deliberate: a fixture with every cell filled cannot
    # tell "never folded" from "folded and empty".
    for day in range(days):
        date = dt.date(2026, 9, 21) + dt.timedelta(days=day)
        base = dt.datetime(date.year, date.month, date.day, 9, 0,
                           tzinfo=dt.UTC).timestamp()
        samples = [rhythm.Sample(ts=base + i * 600, present=(i % 3 != 0),
                                 camera_ok=True) for i in range(6)]
        cells = rhythm.day_cells(samples, heard_at=[base + 120.0])
        seen.update(cells)
        baseline = rhythm.fold_day(baseline, date.isoformat(), cells,
                                   now=base + 3600.0)
    #: WHICH cells those are is the WRITER's to say, not this test's:
    #: `cell_key` reads the hour in `DEFAULT_TZ`, so a UTC timestamp does not
    #: name the cell it lands in. The first version of this fixture asserted
    #: `wkdy:9` for a 09:00 UTC sample and was wrong by the offset.
    return baseline, seen


def test_the_rhythm_grid_is_two_classes_by_twenty_four_hours(store):
    """Read off the WRITER: `rhythm.cell_key` is `wkdy|wknd:hour`, so the grid
    is 48 cells and not RRRobot's 7x48 (day-of-week by half-hours), which is
    what the brief's note carried across."""
    body = domain_views.mind_rhythm(store)
    assert body["shape"] == {"classes": ["wkdy", "wknd"], "hours": 24, "cells": 48}
    assert len(body["cells"]) == 48
    assert {c["cell"] for c in body["cells"]} == {
        f"{k}:{h}" for k in ("wkdy", "wknd") for h in range(24)}


def test_an_unfolded_cell_is_null_and_not_a_probability_of_zero(store):
    """The discriminating case, and the reason this fixture folds weekdays
    only: an hour never folded and an hour folded with nobody there are the
    same colour on a heat row and are NOT the same fact. `n` is 0 for both, so
    the value is the only place the difference can live."""
    baseline, folded_keys = _folded_baseline()
    store.set("state", "mind.rhythm_baseline", {"json": baseline}, writer="test")
    body = domain_views.mind_rhythm(store)
    cells = {c["cell"]: c for c in body["cells"]}

    assert folded_keys, "the fixture folded nothing"
    for key in folded_keys:
        assert cells[key]["n"] > 0, key
        assert isinstance(cells[key]["presence_p"], float), key

    # Never folded: the whole weekend class, and every hour untouched. The
    # fixture is three weekdays on purpose -- a grid with every cell filled
    # cannot tell "never folded" from "folded and empty".
    untouched = [c for k, c in cells.items() if k not in folded_keys]
    assert len(untouched) == 48 - len(folded_keys)
    assert any(k.startswith("wknd:") for k in cells if k not in folded_keys)
    for cell in untouched:
        assert cell["n"] == 0, cell["cell"]
        assert cell["presence_p"] is None, "an unfolded hour reads as p=0"
        assert cell["music_p"] is None
        assert cell["heard_per_hr"] is None


def test_the_rhythm_route_says_why_a_grid_is_empty(store):
    """No baseline is not an empty rhythm: it is a rhythm nobody has folded
    yet, and the route says which."""
    body = domain_views.mind_rhythm(store)
    assert "mind.rhythm_baseline" in body["absent"]
    assert "cells" in body["absent"] and "nightly" in body["absent"]["cells"]
    assert body["days_folded"] == 0
    assert all(c["presence_p"] is None for c in body["cells"])


def test_the_rhythm_route_carries_no_words(store):
    """A deviation has a `kind` and a cell, which are labels. The route serves
    the COUNT and the kinds and never anything a person said."""
    store.set("state", "mind.rhythm_now", {"json": {
        "cell": "wkdy:9", "confidence": "coarse",
        "deviations": [{"kind": "presence", "cell": "wkdy:9", "note": "SHOULD NOT APPEAR"}],
    }}, writer="test")
    body = domain_views.mind_rhythm(store)
    assert body["now"]["cell"] == "wkdy:9"
    assert body["now"]["deviations"] == 1
    assert body["now"]["kinds"] == ["presence"]
    assert "SHOULD NOT APPEAR" not in repr(body)
