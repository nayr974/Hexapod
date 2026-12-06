"""Brief 269 steps 2 and 3: a card that shows part of a list says so.

STEP 2. The Reverie card drew its arms by paging
`/api/mind/curiosities/items` at 50 and filtering to `bucket === "reverie"`
in the browser. That route pages the WHOLE `curiosity.` family newest-first,
so the card showed whichever reverie arms happened to land in the first page
of somebody else's population -- and printed that population's count as its
own denominator. `/api/mind/domain/reverie` scans `curiosity.reverie-` and
nothing else.

STEP 3. A page that shows part of a list says "newest N of M" with M the
population, and names the cap that stopped it. `/api/mind/domain/{name}`
takes no `offset`, so its page cannot walk the rest; what it must not do is
read as the whole of what is there.

THE FIXTURE ARMS REVERIES THROUGH THE WRITER (`residents.arm_curiosity`, the
one `loom.apply` calls at `loom.py:238`), never by writing the rows this
reader expects: a reader's fixture is built by calling the writer (CLAUDE.md),
and that is exactly the rule step 1 of this brief was about.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from mind.residents import arm_curiosity
from mind.reverie import REVERIE

from . import test_console_api as _console_api
from .test_console_api import auth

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

BUNDLE = Path(__file__).resolve().parents[2] / "console" / "index.html"


def code(text: str) -> str:
    """The bundle's JavaScript with its comment lines dropped.

    **THE COMMENTS QUOTE THE CODE THEY REPLACED.** Every change in this
    bundle is explained by a `//:` block naming the old line, so an arm
    asserting that `d.n` is gone fails on the comment that says it is gone.
    The subject is the code, so the comments come out first.
    """
    return "\n".join(line for line in text.splitlines()
                      if not line.lstrip().startswith("//"))

#: Enough reveries to exceed `/items`' default page once the rest of the
#: family is in front of them, and enough family to push them off it. The
#: live store held ~170 curiosity rows when this was written.
REVERIES = 36
OTHERS = 150

#: `curiosity_items` pages at this by default, which is what the old card
#: asked for.
ITEMS_PAGE = 50


@pytest.fixture()
def family(seeded):
    """`OTHERS` plain curiosities, NEWER than `REVERIES` reverie arms.

    Newer on purpose: `/items` is newest-first, so a client filtering its
    first page for reveries finds the fewest exactly when the faculty has
    been quiet and the rest of the mind has not. That is the ordinary case,
    not a contrived one.
    """
    now = 1_790_000_000.0
    armed = []
    for i in range(REVERIES):
        armed.append(arm_curiosity(
            seeded, now=now + i, faculty=REVERIE.name, kind=REVERIE.name,
            arm_id=f"{REVERIE.prefix}{i:04x}",
            question=f"a thing reverie wondered about, number {i}",
            watch_terms=["a-watch-term"], refractory_s=600.0))
    for i in range(OTHERS):
        arm_curiosity(
            seeded, now=now + REVERIES + i, faculty="loom", kind="loom",
            arm_id=f"loom-{i:04x}",
            question=f"a thing the loom wondered about, number {i}",
            watch_terms=["a-watch-term"], refractory_s=600.0)
    return armed


def test_the_domain_route_answers_this_facultys_own_population(
        client, family) -> None:
    """`total` is the reverie count, not the curiosity family's."""
    body = client.get("/api/mind/domain/reverie", headers=auth()).json()
    assert body["total"] == REVERIES, body["total"]
    assert body["returned"] == REVERIES, "200 is above today's population"
    assert body["truncated"] is None
    assert {it["bucket"] for it in body["items"]} == {"reverie"}

    family_page = client.get("/api/mind/curiosities/items", headers=auth()).json()
    assert family_page["total"] == REVERIES + OTHERS
    assert family_page["total"] != body["total"], (
        "the two populations must differ or this fixture proves nothing")


def test_what_the_pre_fix_card_would_have_drawn(client, family) -> None:
    """THE MEASUREMENT THE CHANGE IS FOR, taken rather than asserted.

    This is 262's card in Python: one page of `/items` at its default 50,
    filtered to the reverie bucket, with the route's own count underneath.
    It is kept as an arm so the defect stays reproducible after the card
    that had it is gone.
    """
    page = client.get(f"/api/mind/curiosities/items?limit={ITEMS_PAGE}",
                      headers=auth()).json()
    drawn = [it for it in page["items"] if it["bucket"] == "reverie"]
    print(f"PRE-FIX CARD: drew {len(drawn)} reverie arms of {REVERIES}, "
          f"under a denominator of {page['total']}")
    assert len(drawn) < REVERIES, (
        "the fixture did not push the reveries off the first page", len(drawn))
    #: AND THE DENOMINATOR UNDER THEM WAS THE WHOLE FAMILY'S.
    assert page["total"] == REVERIES + OTHERS
    #: So the card said "N of 186" about a faculty holding 36, with N
    #: neither of those numbers.
    assert len(drawn) != page["total"]


def test_the_domain_route_discloses_the_bound_that_stopped_its_page(
        client, family) -> None:
    """269 step 3 server-side: the cap by name and value, on both branches.

    The scan branch and the row branch are different code paths and the
    brief's ruling is about the route, so both are driven here.
    """
    from brain.console.domain_views import ITEM_LIMIT

    scan_served = client.get("/api/mind/domain/reverie", headers=auth()).json()
    assert scan_served["cap"] == {"name": "ITEM_LIMIT", "value": ITEM_LIMIT,
                                  "scanned": REVERIES, "capped": False}

    #: Asked for fewer than there are: `truncated` fires and the cap names
    #: the CALLER's bound, because that is the one that bit.
    short = client.get("/api/mind/domain/reverie?limit=10", headers=auth()).json()
    assert short["returned"] == 10 and short["total"] == REVERIES
    assert short["truncated"] == "limit"
    assert short["cap"] == {"name": "limit", "value": 10,
                            "scanned": 10, "capped": True}

    #: The row branch, through a domain that has one.
    from mind.common import write_state
    rows = client.get("/api/mind/domain/opinions", headers=auth())
    assert rows.status_code == 200
    assert "cap" in rows.json(), "the row branch must disclose it too"
    assert write_state is not None  # the writer is the fixture's, named above


def test_the_empty_store_renders_and_says_nothing_rather_than_zero(
        client, seeded) -> None:
    """269 step 5: the empty store, through the route the card reads.

    An empty faculty answers `total: 0` -- a reading -- and a faculty whose
    row was never written says so in `absent`. Both are drawn; neither is a
    fault.
    """
    body = client.get("/api/mind/domain/reverie", headers=auth()).json()
    assert body["total"] == 0 and body["returned"] == 0
    assert body["items"] == []
    assert body["truncated"] is None
    assert "reverie" in body["absent"], body["absent"]


def test_the_route_the_card_reads_is_behind_the_token(client) -> None:
    """269 step 5: 401 before any read, on the route step 2 moved to."""
    assert client.get("/api/mind/domain/reverie").status_code == 401
    assert client.get("/api/mind/domain/reverie",
                      headers={"Authorization": "Bearer wrong"}).status_code == 401


# --------------------------------------------------------------- the console


@pytest.fixture()
def card() -> str:
    source = BUNDLE.read_text(encoding="utf-8")
    #: BRIEF 649: the card after Reverie is Preoccupation now (the Rhythm row
    #: card folded into Rhythm), and a missing marker cuts nothing at all.
    assert '["Preoccupation"' in source
    return code(source.split('["Reverie", {', 1)[1].split('["Preoccupation"', 1)[0])


def test_the_reverie_card_reads_the_domain_route_and_filters_nothing(
        card: str) -> None:
    """Step 2 on the page: its own route, one read, no client-side bucket."""
    assert 'itemsList("/api/mind/domain/reverie"' in card
    assert "/api/mind/curiosities/items" not in card, (
        "the card is back on the shared family route")
    assert "it.bucket" not in card, "the client-side filter is back"
    #: ONE READ: `ITEM_LIMIT` is 200 and the population is ~36.
    assert "limit: 200" in card


def test_the_list_helper_takes_its_denominator_from_total(card: str) -> None:
    """`total` is the population everywhere; `n` meant two things.

    Asserted over the whole bundle rather than the card, because
    `itemsList` is shared and the denominator is its business.
    """
    source = BUNDLE.read_text(encoding="utf-8")
    helper = code(
        source.split("function itemsList(", 1)[1].split("\nconst badge", 1)[0])
    assert "total = d.total;" in helper
    assert "d.n" not in helper, "`n` is back as a denominator"
    assert "newest " in helper and "of an unknown total" in helper
    #: And the cap is named when it bit, rather than the list ending silently.
    assert "cap.name" in helper and "cap.value" in helper
    assert "opts.filter" not in helper, "the filter is back"


def test_the_domain_page_says_newest_n_of_m_and_names_its_cap() -> None:
    """Step 3 on the page: `#/think/<domain>` is `mindDomainPage`.

    It drew `tile("items", d.n)`, which went to a dash on every row-served
    domain the moment step 4 removed the `n` that meant the page there.
    """
    source = BUNDLE.read_text(encoding="utf-8")
    page = code(source.split("function mindDomainPage(", 1)[1].split(
        "\nfor (const spec of DOMAINS)", 1)[0])
    assert "d.n" not in page, "the page reads the removed `n` again"
    assert 'tile("items", d.total' in page
    assert "of an unknown total" in page
    assert "newest " in page
    assert "d.cap.name" in page, "a truncated page must name its bound"
    #: AND IT SAYS WHERE THE REST ARE, because this route cannot page.
    assert "pages by offset" in page
