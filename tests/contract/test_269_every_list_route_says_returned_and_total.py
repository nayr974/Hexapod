"""Brief 269 step 4: `n` meant two things, so the vocabulary is pinned.

THE RULING. Every list route answers `returned` (this page) and `total` (the
population, `null` when the route cannot know it, beside the cap that bounds
the scan). `n` is kept only where it already meant the population and is then
an alias of `total`; where it meant the page it is REMOVED, because a count
whose meaning changes is renamed rather than redefined (CLAUDE.md, the
suite-count rule).

WHAT `n` ACTUALLY MEANT, measured rather than assumed. The brief named two
readings -- the population on `/api/mind/curiosities/items` and
`/api/mind/domain/*`, the page on `/api/perception/objects` and the paged SQL
routes. There was a third, inside one function: `domain_views.mind_domain`
answered the POPULATION from its scan branch and the PAGE from its row branch.
That is what made `/api/mind/domains` report `n: 1` for every row-served
domain however many it held, since the catalogue asks each domain for one
item to stay cheap.

THE PIN IS DERIVED FROM `CONTRACT_ROUTES`, not from a list typed here: a new
list route is caught because it is discovered by its own payload. A route
whose answer carries a list of objects IS a list route, and must speak the
vocabulary.
"""

from __future__ import annotations

import json
import time
from typing import Any

import pytest

from . import test_console_api as _console_api
from .test_console_api import CONTRACT_ROUTES, auth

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

#: Enough of a path for each parameter to reach a real answer rather than a
#: 404: the pin is about the SHAPE of a 200, so a route that cannot be
#: reached is reported, never silently skipped.
PARAMS = {
    "{table}": "state",
    "{key}": "mute",
    "{action}": "mute",
    "{id}": "speaker_0",
    "{prompt_id}": "1",
}
#: `{name}` IS THREE DIFFERENT PARAMETERS ON THREE ROUTES, AND THE THIRD WAS
#: MISSING (269 step 5). Without `/api/series/{name}` here, `concrete()` fell
#: through to the knob default, `/api/series/gate.floor` answered 404, and the
#: fixture below keeps only 200s -- so the sweep silently skipped a list route
#: that published `n` as the PAGE, which is the one reading the ruling
#: removes. The hole was in the PARAMETER TABLE, not in the discriminator:
#: a derived pin is only as derived as its ability to reach what it derives
#: over, which is why `test_every_contract_route_was_either_reached_or_named`
#: now fails on an unreachable route instead of losing it.
NAMES = {"/api/mind/domain/{name}": "curiosity",
         "/api/knobs/{name}": "gate.floor",
         "/api/series/{name}": "second_pass.ms"}


def concrete(path: str) -> str:
    out = path
    for token, value in PARAMS.items():
        out = out.replace(token, value)
    return out.replace("{name}", NAMES.get(path, "gate.floor"))


#: NOT POLLED, each for a reason that is about the route and not about this
#: pin. `/api/events` is an SSE stream and never completes a GET -- it hung
#: this fixture for two minutes before it was named here -- and the rest dial
#: the Pi, which is another box this box must not reach from a test. None of
#: them answers a page of store rows, so none is a list route.
NOT_POLLED = {
    "/api/events": "an SSE stream: a GET never returns",
    "/api/perception/frame": "proxies the Pi's camera",
    "/api/perception/mint-crop": "proxies the Pi's camera",
    "/api/perception/object_bearing": "asks the Pi for its own pose",
    "/api/perception/attention/refresh_target": "a command to the Pi",
    #: BRIEF 780: one stored crop's bytes, never a page of rows.
    "/api/yardstick/frame": "a stored crop's bytes, not a page of rows",
}


#: POLLED AND ANSWERED SOMETHING OTHER THAN 200, each for a reason about the
#: fixture rather than about the route (269 step 5). These are NOT exempt from
#: the ruling -- they are routes this fixture cannot bring to a 200, and they
#: are named so that "the sweep could not reach it" and "the sweep found
#: nothing wrong with it" stop looking the same from outside.
NOT_REACHED = {
    "/api/prompt": "503: no prompt build on the console fixture's store",
    "/api/prompt/latest": "503: no prompt build on the console fixture's store",
    "/api/prompt/{prompt_id}": "503: no prompt build on the console fixture's store",
    "/api/perception/faces.json": "503: the face index is perception's, not here",
    "/api/state/{table}/{key}": "404: one row, and the fixture seeds no `state.mute`",
    "/api/mind/pages/{page_id}": "400: one topic page, and the unfilled parameter is no page id",
}


def get_routes() -> list[str]:
    return [p for method, p in CONTRACT_ROUTES
            if method == "GET" and p not in NOT_POLLED]


#: A COUNT OF THE LIST IS WHAT MAKES A ROUTE THIS RULING'S BUSINESS. A
#: composite answer that happens to embed objects -- `/api/health`,
#: `/api/jobs` -- is not a page of items and publishes no count of one; the
#: ruling is about what `n` and `count` MEAN on routes that publish them, so
#: the discriminator is the count, not the list.
COUNT_KEYS = ("count", "n", "returned", "total")

#: The catalogue is a list of DOMAINS, each carrying its own counts, so the
#: vocabulary belongs on its rows and not on its envelope. Named here rather
#: than left to fall out of the discriminator, because "it did not match" and
#: "it is exempt for a reason" must not look the same.
CATALOGUE = "/api/mind/domains"

#: THE CENSUS ROUTE ALREADY SPENDS THE WORD `total`, ON A DICT.
#: `/api/mind/curiosities` counts by prefix and pages nothing: `buckets` is a
#: breakdown and `render_rows` a per-prefix table, and its `total` is the
#: census summary object, not a population integer. The ruling's vocabulary
#: therefore cannot be imposed on it without changing the meaning of a key
#: that is already right, so it is exempt -- and the collision is pinned
#: below rather than left for the next reader to trip over.
CENSUS = "/api/mind/curiosities"


def list_keys(body: Any) -> list[str]:
    """The payload keys holding a page of objects, on a route that counts it."""
    if not isinstance(body, dict) or not any(k in body for k in COUNT_KEYS):
        return []
    return [k for k, v in body.items()
            if isinstance(v, list) and all(isinstance(i, dict) for i in v)]


@pytest.fixture()
def statuses(client, seeded) -> dict[str, int]:
    """Every GET route in the contract and the status it answered.

    Separate from `answers` because `answers` keeps only 200s, and the hole
    step 5 found is exactly what that discards: a route that 404s out of the
    sweep leaves no trace in a dict of bodies.
    """
    return {path: client.get(concrete(path), headers=auth()).status_code
            for path in get_routes()}


def test_every_contract_route_was_either_reached_or_named(statuses) -> None:
    """A route the sweep cannot reach is NAMED, never silently dropped.

    THIS IS THE ARM THAT WOULD HAVE CAUGHT STEP 4'S OWN HOLE.
    `/api/series/{name}` took the knob default `gate.floor`, answered 404,
    and vanished from `answers` -- so the ruling was published as pinned
    "over `CONTRACT_ROUTES`" while one list route in the contract had never
    been asked. The fixture's docstring already claimed a route that cannot
    be reached "is reported, never silently skipped"; nothing asserted it,
    and a pin with no verifier pins nothing (CLAUDE.md).
    """
    missed = {p: code for p, code in statuses.items()
              if code != 200 and p not in NOT_REACHED}
    assert not missed, (
        "unreachable and unnamed: give each a real parameter in `PARAMS`/"
        "`NAMES` so it is swept, or name it in `NOT_REACHED` with why", missed)
    #: AND THE NAMED LIST IS NOT A DUMPING GROUND: a route that starts
    #: answering 200 is removed from it rather than left excused for ever.
    stale = [p for p in NOT_REACHED if statuses.get(p) == 200]
    assert not stale, ("these answer 200 now; drop them from NOT_REACHED", stale)
    assert set(NOT_REACHED) <= set(statuses), (
        set(NOT_REACHED) - set(statuses), "a name that is not a polled route")


def test_the_series_route_is_in_the_sweep_and_its_page_count_is_not_n(
        answers) -> None:
    """269 step 5, the route step 4 never asked.

    `/api/series/{name}` published `n: len(points)` -- the PAGE -- which is
    the reading the ruling removes rather than redefines. Pinned by name
    here as well as by the derived arm above, because the derived arm only
    fires while the route is reachable and this one says what the right
    answer is.
    """
    body = answers["/api/series/{name}"]
    assert "points" in body and isinstance(body["points"], list)
    assert "n" not in body, "`n` here was the page; it is removed, not redefined"
    assert body["returned"] == len(body["points"])
    assert body["cap"]["name"] == "scan"
    #: An untruncated read knows its window's population; a truncated one
    #: does not and says so rather than serving the page as the whole.
    if body["truncated"] is None:
        assert body["total"] == body["returned"]
        assert body["total_unknown"] is None
    else:
        assert body["total"] is None
        assert body["truncated"] in body["total_unknown"]


@pytest.fixture()
def answers(client, seeded) -> dict[str, Any]:
    """Every GET route in the contract, answered once against the seeded store."""
    #: The curiosity routes answer an empty page on the console fixture's own
    #: store, and an empty page cannot show which key holds the items. Two
    #: rows through the writer's own prefix make the page real.
    from brain.console.domain_views import CURIOSITY_PREFIX
    from mind.common import write_state
    for i in range(2):
        write_state(seeded, f"{CURIOSITY_PREFIX}pin-{i}",
                    {"text": f"a curiosity {i}", "ts": 1_790_000_000.0 + i},
                    writer="mind.residents")

    out = {}
    for path in get_routes():
        target = concrete(path)
        response = client.get(target, headers=auth())
        if response.status_code == 200:
            out[path] = response.json()
    return out


def test_at_least_the_known_list_routes_were_reached(answers) -> None:
    """The pin is worth nothing if the fixture reached none of them.

    The denominator first: a derived check that discovers zero list routes
    would pass in silence, which is the failure mode this names.
    """
    found = {p for p, body in answers.items() if list_keys(body)}
    for expected in ("/api/mind/curiosities/items", "/api/mind/domain/{name}",
                     "/api/knobs", "/api/state/{table}"):
        assert expected in found, (expected, sorted(found))


def test_every_list_route_answers_returned_and_total(answers) -> None:
    """The ruling, over whatever `CONTRACT_ROUTES` holds today."""
    for path, body in answers.items():
        keys = list_keys(body)
        if not keys or path in (CATALOGUE, CENSUS):
            continue
        assert "returned" in body, (path, "no `returned`", keys)
        assert isinstance(body["returned"], int), (path, body["returned"])
        assert "total" in body, (path, "no `total`", keys)
        assert body["total"] is None or isinstance(body["total"], int), (
            path, body["total"])


def test_where_n_survives_it_is_an_alias_of_total_and_never_the_page(answers) -> None:
    """`n` is one thing everywhere it appears, and that thing is `total`."""
    seen = []
    for path, body in answers.items():
        if not isinstance(body, dict) or "n" not in body or path in (CATALOGUE, CENSUS):
            continue
        seen.append(path)
        assert body["n"] == body["total"], (
            path, "`n` must be the population, never the page",
            body["n"], body.get("returned"), body["total"])
    assert seen, "no route carries `n` any more; drop this arm if that is meant"


def test_a_total_read_off_a_capped_scan_discloses_the_cap_by_name_and_value(
        answers) -> None:
    """A population from a bounded scan is that scan's, so the bound travels.

    `/api/perception/objects` scans `OBJECT_SCAN` rows and `/api/knobs` is
    bounded by `MAX_LIMIT`; both publish a total, so both must say what
    bounded it.
    """
    from brain.console.domain_views import OBJECT_SCAN

    objects = answers["/api/perception/objects"]
    assert objects["cap"]["name"] == "OBJECT_SCAN"
    assert objects["cap"]["value"] == OBJECT_SCAN
    assert objects["cap"]["capped"] is False
    assert "n" not in objects, (
        "`n` here was the page while `n` elsewhere was the population; it is "
        "removed rather than redefined")

    knobs = answers["/api/knobs"]
    assert knobs["cap"]["name"] == "MAX_LIMIT" and knobs["total"] == knobs["returned"]


def test_a_route_that_cannot_know_the_population_says_so_rather_than_guessing(
        answers) -> None:
    """The paged SQL routes answer `total: null` WITH the reason.

    The store has no COUNT, so these genuinely cannot answer it; the ruling's
    provision is that they say null, and a card then says "of an unknown
    total" instead of printing the page as the population.
    """
    for path in ("/api/turns", "/api/runs", "/api/ledger", "/api/state/{table}"):
        body = answers[path]
        assert body["total"] is None, (path, body["total"])
        assert "store has no COUNT" in body["total_unknown"], path
        assert body["returned"] == body["count"], (
            path, "`count` is kept and is the page, unchanged in meaning")


def test_the_catalogue_counts_the_population_not_the_page(client, seeded) -> None:
    """`/api/mind/domains` asks each domain for ONE item; it must not report 1.

    Measured on the pre-fix tree: a `mind.opinions` row carrying seven
    answered `n: 1` in the catalogue and `n: 7` on its own page. The
    catalogue is the console's domain map, so every row-served domain on it
    read 1.
    """
    from mind.common import write_state

    write_state(seeded, "mind.opinions",
                {"opinions": {f"k{i}": {"text": f"opinion {i}"} for i in range(7)}},
                writer="t")
    catalogue = client.get("/api/mind/domains", headers=auth()).json()
    row = [d for d in catalogue["domains"] if d["domain"] == "opinions"][0]
    assert row["total"] == 7 and row["n"] == 7, row
    assert row["returned"] == 1, "the catalogue still reads only one item"

    page = client.get("/api/mind/domain/opinions", headers=auth()).json()
    assert page["total"] == 7 and page["returned"] == 7


def test_nothing_was_excluded_from_the_sweep_without_a_reason() -> None:
    """The exclusions are a named list, not a silent filter.

    A pin that quietly drops routes pins less than it looks like it does, so
    every skipped route is here with why, and every name must still be a
    route in the contract.
    """
    contract = {p for method, p in CONTRACT_ROUTES if method == "GET"}
    assert set(NOT_POLLED) <= contract, set(NOT_POLLED) - contract
    assert all(reason for reason in NOT_POLLED.values())


def test_the_catalogue_speaks_the_vocabulary_on_its_ROWS(answers) -> None:
    """`/api/mind/domains` is a list of domains, each with its own counts.

    Exempt from the envelope arm above and pinned here instead, so the
    exemption cannot quietly become "the catalogue says nothing".
    """
    rows = answers[CATALOGUE]["domains"]
    assert rows, "the catalogue is empty; this arm would pass on nothing"
    for row in rows:
        assert "returned" in row and isinstance(row["returned"], int), row
        assert row["total"] is None or isinstance(row["total"], int), row
        assert row["n"] == row["total"], (row["domain"], "`n` is the population")


def test_the_census_routes_total_is_a_summary_and_not_a_population(answers) -> None:
    """A name collision, recorded where it will be read.

    `/api/mind/curiosities` published `total` as a dict long before this
    ruling chose the same word for the population. It pages nothing, so
    nothing is ambiguous in practice -- but a reader who learns `total: int`
    from every other route would misread this one, and that is worth an arm
    rather than a comment.
    """
    body = answers[CENSUS]
    assert isinstance(body["total"], dict), (
        "if this ever becomes an int the two meanings have merged silently")
    assert "returned" not in body, "the census pages nothing"
    assert isinstance(body["total"]["n"], int)


def test_the_faces_feed_the_sweep_reads_is_the_FIXTURES_and_never_the_BOXS(
        app, client, tmp_path) -> None:
    """269 step 7: a pin that was red on one box and green on the other.

    `test_every_contract_route_was_either_reached_or_named` failed on
    gx10-1's clean worktree at `origin/main` and passed on gx10-2 off the
    same commit. `NOT_REACHED` names `/api/perception/faces.json` a 503;
    the route read `default_faces_path()`, which is
    `$XDG_RUNTIME_DIR/hexapod/faces.json`, which the LIVE PERCEPTION UNIT
    rewrites every tick -- so the route answered 200 where perception runs
    and 503 where it does not, and the anti-dumping-ground check fired
    correctly about an entry that was never stale.

    The entry was right and the arm was right; the FIXTURE was wrong, and
    it was wrong in a way the file already knew about. `app` has pinned
    `api.frame_path` inside `tmp_path` since 2026-10-02, when enabling
    `PERCEPTION_FRAME_SNAPSHOT=1` on gx10-1 made that file exist and broke
    a different contract test the same way, and the comment there ends "A
    contract test must not depend on which producers a box happens to
    run." `faces_path` is the second of this api's two producer-written
    paths and had no such line.

    So this asserts the pin itself rather than the symptom: the path the
    route reads is the fixture's, inside `tmp_path`, on every box.
    """
    api = app.state.console
    from brain.console.api import default_faces_path

    assert api.faces_path.parent == tmp_path, (
        "the faces feed must be the fixture's; a path outside tmp_path is a "
        "path some box's producer can write", api.faces_path)
    assert api.faces_path != default_faces_path(), (
        "the route must not read the box's own runtime feed")
    assert not api.faces_path.exists(), "and the fixture never writes it"

    #: THE PATH IS THE ONE ACTUALLY READ, not merely the one set: planting a
    #: feed there turns the 503 into a 200, which is the same lever the live
    #: unit pulls on gx10-1 -- so this arm reproduces that box's condition
    #: on a box where perception never runs.
    assert client.get("/api/perception/faces.json",
                      headers=auth()).status_code == 503
    #: `ts` IS NOW AND NOT 0: the route 503s a feed older than
    #: `faces_stale_s` (1.5 s), so a zero stamp proves the fixture's path is
    #: unread when in fact it was read and correctly refused. The first
    #: version of this arm wrote 0 and failed here, which is the arm
    #: catching its own driver rather than the code.
    api.faces_path.write_text(
        json.dumps({"faces": [], "ts": time.time()}), encoding="utf-8")
    assert client.get("/api/perception/faces.json",
                      headers=auth()).status_code == 200, (
        "the fixture's path is not the one the route reads, so pinning it "
        "pins nothing")
