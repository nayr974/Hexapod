"""262 AMENDMENT: every domain item page shows the sentence its writer wrote.

**WHAT WENT WRONG, AND WHY THE FIXTURES HERE ARE BUILT BY CALLING WRITERS.**
262 gave `_text_shape` the text and taught it to read `text` or `question`.
Neither is a name the four list-and-dict mind domains use: `preoccupation`
writes `concern`, `becoming` writes `summary` on an opinion row, `intentions`
writes `do`, and `belief` writes `verdict`. So the "what it says" column
262 added was EMPTY on every domain item page, and the only place the
headline worked was the curiosities items route.

It stayed invisible because every fixture in `test_console_domains.py` is a
hand-built payload spelling `text` — a reader's fixture agreeing with a
reader. gx10-1 found it by driving the live console, where the one real
preoccupation rendered with `chars` 0. Each arm below reaches its state
THROUGH THE WRITER, which is the rule (CLAUDE.md) and the only shape that
could have caught this.
"""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

from brain.console import domain_views

from mind import becoming, belief, common, intentions, preoccupation


def _writer_built_preoccupation(store, now: float) -> str:
    """One concern, written by `preoccupation._commit` itself."""
    said = "whether the fridge hum is new or whether I stopped hearing it"
    preoccupation._commit(store, now, said, [], [])
    return said


def test_262c_A_PREOCCUPATION_SHOWS_THE_CONCERN_ITS_WRITER_WROTE(seeded):
    """**THE ARM THAT FAILS ON PRE-FIX CODE.** `_text_shape` read
    `("text", "question")`; the writer at `preoccupation.py:480` writes
    `concern`. Pre-fix this returns `text == ""` and `chars == 0`, which is
    exactly what Ryan's console showed him.
    """
    said = _writer_built_preoccupation(seeded, 1_700_000_000.0)

    body = domain_views.mind_domain(seeded, "preoccupation")
    assert body["total"] == 1, "the writer's concern did not reach the route"
    item = body["items"][0]
    assert item["text"] == said
    assert item["chars"] == len(said)
    assert item["words"] == len(said.split())
    #: the response SAYS which field it read, so an empty column can never
    #: again be ambiguous between "no sentence" and "looked in the wrong place"
    assert item["says_field"] == "concern"


def test_262c_B_AN_OPINION_SHOWS_ITS_SUMMARY(seeded):
    """`becoming.opinion_add` writes the sentence under `summary`
    (`becoming.py:1463`), and opinions is a DICT keyed by slug."""
    said = "the small lamp is better than the overhead one after dark"
    state: dict = {}
    becoming.opinion_add(state, "the small lamp", kind="preference",
                         subject="reachy", stance=0.6, summary=said,
                         source="conversation", date="2026-10-23", ref=None)
    seeded.set("state", "mind.opinions", {"json": state}, writer="test")

    item = domain_views.mind_domain(seeded, "opinions")["items"][0]
    assert item["text"] == said
    assert item["says_field"] == "summary"


def test_262c_C_AN_INTENTION_SHOWS_WHAT_IT_MEANS_TO_DO(seeded):
    """`intentions.new_intention` writes the sentence under `do`
    (`intentions.py:186`)."""
    said = "ask him how the calf count turned out"
    row = intentions.new_intention(said, date="2026-10-23", now=1_700_000_000.0)
    intentions.add(seeded, row)

    item = domain_views.mind_domain(seeded, "intentions")["items"][0]
    assert item["text"] == said
    assert item["says_field"] == "do"


def _writer_built_conjectures(store, now: float) -> dict:
    """Cells written by `belief.tally` itself.

    `predict.truth` always reports `exchange` and `quiet` observable, so one
    `tally` call writes two EARNING cells with no store rows at all — and an
    EARNING cell is precisely the un-graduated case, the one whose sentence
    is its KEY.
    """
    belief.tally(store, now)
    return belief.load(store).get("conjectures") or {}


def test_262c_D1_AN_UNGRADUATED_CONJECTURE_SHOWS_ITS_KEY(seeded):
    """**THE FALLBACK, AND THE MIND OWNS IT.** A cell carries no `verdict`
    until it graduates, and `mind.belief.cell_sentence` has always rendered
    such a cell as its KEY (`belief.py:262` called it inline before this
    amendment lifted it). The console is asserted EQUAL to that function
    rather than reproducing the `or`: two spellings of one rule is how
    `pcm_sec` happened.
    """
    cells = _writer_built_conjectures(seeded, 1_700_000_000.0)
    assert cells, "belief.tally wrote no conjecture"
    assert not any(c.get("verdict") for c in cells.values()), (
        "this fixture is meant to be un-graduated")

    items = domain_views.mind_domain(seeded, "belief")["items"]
    assert items, "the writer's conjectures did not reach the route"
    assert {i["text"] for i in items} == {
        belief.cell_sentence(c, k) for k, c in cells.items()}
    #: and that IS the key, said plainly rather than left to the equality
    assert {i["text"] for i in items} <= set(cells)
    #: **`says_field` NAMES THE ACCESSOR, NOT A FIELD, AND THAT IS THE
    #: TRUTHFUL ANSWER HERE.** Belief's sentence does not come out of a key
    #: this module read; it comes out of `mind.belief.cell_sentence`, which
    #: decided between the verdict and the key by its own rule. Reporting
    #: `verdict` or `<the item's key>` would be this module INFERRING which
    #: branch the mind took -- the text and `item_key` below are the
    #: readings, and they are asserted instead.
    assert all(i["says_field"] == "<the writer's own accessor>" for i in items)
    assert all(i["item_key"] in cells for i in items)


def test_262c_D2_A_GRADUATED_CONJECTURE_SHOWS_ITS_VERDICT(seeded):
    """The other branch. The cell is `belief.tally`'s and the verdict string
    is `belief.verdict_text`'s — the writer's own renderer, not a literal
    typed here — and it is placed through `common.write_state` (a seed's write; belief's own
    writers are guarded since 552) with belief's own
    STATE and WRITER constants. Driving a real graduation needs 48 samples
    whose conditional rate differs from the base by 0.25 across two
    time-of-day buckets; that is a `belief` test's job, and what this arm
    owns is only that the CONSOLE reads a filled `verdict` instead of the key.
    """
    cells = _writer_built_conjectures(seeded, 1_700_000_000.0)
    key = sorted(cells)[0]
    bucket, _, event = key.partition(":")
    said = belief.verdict_text(bucket or "day", event or "exchange",
                               {"cond": 0.9, "base": 0.4, "alpha": 45.0,
                                "samples": 50.0})
    cells[key]["verdict"] = said
    cells[key]["status"] = belief.GRADUATED
    state = belief.load(seeded)
    state["conjectures"] = cells
    common.write_state(seeded, belief.STATE, state, writer=belief.WRITER)

    items = domain_views.mind_domain(seeded, "belief")["items"]
    shown = {i["text"] for i in items}
    assert said in shown, "the graduated cell still shows its key"
    assert said == belief.cell_sentence(cells[key], key)
    verdict_items = [i for i in items if i["text"] == said]
    assert verdict_items[0]["says_field"] == "<the writer's own accessor>"
    #: the discriminator between the two branches is the TEXT, which is the
    #: thing that actually differs: the verdict here, the key in D1.
    assert verdict_items[0]["text"] != verdict_items[0]["item_key"]


def test_262c_E_EVERY_SERVED_DOMAIN_DECLARES_ITS_SENTENCE_FIELD():
    """No domain may fall back to a default that could be wrong: the whole
    defect was one list of names standing in for six writers."""
    for name, spec in domain_views.MIND_DOMAINS.items():
        assert spec.get("says"), f"{name} declares no sentence field"
        assert all(isinstance(f, str) and f for f in spec["says"]), name


def test_262c_F_THE_SENTENCE_FIELDS_ARE_THE_WRITERS_OWN_CONSTANTS():
    """Imported, never spelled here: a rename at the writer is a NameError
    in the console rather than a silently empty column."""
    assert domain_views.MIND_DOMAINS["preoccupation"]["says"] == (
        preoccupation.SENTENCE_FIELD,)
    assert domain_views.MIND_DOMAINS["opinions"]["says"] == (
        becoming.OPINION_SENTENCE_FIELD,)
    assert domain_views.MIND_DOMAINS["intentions"]["says"] == (
        intentions.SENTENCE_FIELD,)
    assert domain_views.MIND_DOMAINS["belief"]["says"] == (
        belief.SENTENCE_FIELD,)


def test_262c_G_EACH_CONSTANT_NAMES_A_KEY_ITS_WRITER_ACTUALLY_WRITES():
    """The constant is only worth importing if it is true of the writer.
    Read from the writer's SOURCE by AST, not from a payload we built."""
    cases = [
        (preoccupation, preoccupation.SENTENCE_FIELD),
        (intentions, intentions.SENTENCE_FIELD),
        (becoming, becoming.OPINION_SENTENCE_FIELD),
        (belief, belief.SENTENCE_FIELD),
    ]
    for module, field in cases:
        src = Path(inspect.getsourcefile(module)).read_text()
        tree = ast.parse(src)
        written = {
            node.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        }
        keywords = {
            kw.arg for node in ast.walk(tree)
            if isinstance(node, ast.Call) for kw in node.keywords if kw.arg
        }
        assert field in written or field in keywords, (
            f"{module.__name__} never writes {field!r}")


def test_262c_H_A_PUBLISHED_PRIVACY_STRING_MATCHES_ITS_OWN_PAYLOAD(seeded):
    """**THE PIN THE AMENDMENT ASKS FOR.** `mind_domain` served
    "this route never carries the text" on the same response whose `items[]`
    carried it. Any route that returns items with text must not claim
    otherwise, and the three routes that carry no text keep saying so.
    """
    _writer_built_preoccupation(seeded, 1_700_000_000.0)
    denials = ("never carries the text", "lengths, stamps and labels only",
               "counts and ages only", "counts and probabilities only")

    carries = domain_views.mind_domain(seeded, "preoccupation")
    assert any(i["text"] for i in carries["items"]), "fixture carries no text"
    claim = carries["privacy"]
    assert not any(d in claim for d in denials), (
        f"a route carrying text claims otherwise: {claim!r}")

    #: the three that carry no items of his keep their denial, checked here
    #: rather than left to a reader to assume
    for route, body in (
        ("mind_domains", domain_views.mind_domains(seeded)),
        ("mind_rhythm", domain_views.mind_rhythm(seeded)),
        ("mind_curiosities", domain_views.mind_curiosities(seeded)),
    ):
        text_bearing = [i for i in body.get("items", []) if i.get("text")]
        assert not text_bearing, f"{route} now carries text; its claim needs review"
        assert body["privacy"], route


def test_262c_I_A_DOMAIN_THAT_NEEDS_A_CAPABILITY_SAYS_SO(seeded, monkeypatch):
    """**THE `needs` TEXT WAS BEING CLOBBERED AND HAD NEVER REACHED A READER.**

    Task 112 C.6 added `needs` so "a domain that needs a capability this
    route does not have says so, instead of reporting an empty list as a
    measurement". Both it and the generic "carries no `items` list" line
    keyed `absent` by the container, and the only two domains with a `needs`
    -- `curiosity` and `reverie` -- both spelled their container `items`, so
    the generic line overwrote the specific one every time. Found by gx10-1
    driving 263's question at the live store.

    **THE SUBJECT IS NOW SYNTHETIC AND THAT IS THE POINT.** Both real
    `needs` domains are served by the prefix scan this amendment wired, so
    neither declares one any more -- the clobber is unreachable through
    them. The property still has to hold for the next domain that needs a
    capability this route does not have, and a test that quietly stopped
    testing anything when its subjects were fixed is the reachability fault
    this file records twice over. So one is registered.
    """
    spec = {"key": "mind.synthetic", "items": "items",
            "says": ("text",),
            "needs": "a state-prefix scan of `synthetic.%`",
            "what": "a domain this route cannot serve yet"}
    monkeypatch.setitem(domain_views.MIND_DOMAINS, "synthetic", spec)
    seeded.set("state", "mind.synthetic", {"json": {"other": 1}},
               writer="test-262c")

    said = domain_views.mind_domain(seeded, "synthetic")["absent"]["synthetic.items"]
    assert "needs" in said, said
    assert "synthetic.%" in said, said
    assert "carries no `items` list" not in said, said


def test_262c_J_THE_ABSENCE_KEY_IS_THE_CONTAINERS_NAME_WHATEVER_IT_IS(seeded,
                                                                      monkeypatch):
    """**gx10-1's mirror of the clobber, and the reason `setdefault` alone
    was a fix for the instance and not the family.**

    The specific line hardcoded `.items` while the generic derived
    `spec["items"]`. Today's two needs-declaring domains both spell their
    container `items`, so the keys collide and specific-first is enough. A
    needs-declaring domain with any OTHER container would have stopped
    colliding: the specific entry would name no container, and the generic
    branch would not fire. Both the diff and every existing test would have
    looked right, because no such domain exists.

    So one is driven here. The population is the thing under test, which is
    why the domain is added rather than waited for.
    """
    spec = {"key": "mind.synthetic", "items": "arms",
            "says": ("text",), "needs": "a scan of `synthetic.%`",
            "what": "a domain whose container is not `items`"}
    monkeypatch.setitem(domain_views.MIND_DOMAINS, "synthetic", spec)
    seeded.set("state", "mind.synthetic", {"json": {"other": 1}},
               writer="test-262c")

    absent = domain_views.mind_domain(seeded, "synthetic")["absent"]

    assert "synthetic.arms" in absent, absent
    assert "synthetic.items" not in absent, "the key named no container"
    assert "needs" in absent["synthetic.arms"], absent


def test_262c_K_AN_EMPTY_CONTAINER_IS_NOT_A_MISSING_ONE(seeded):
    """**gx10-1's third catch, measured against the live store.**

    Pre-amendment an empty dict became `[]` at the dict conversion, which IS
    a list, so the list branch took it, appended nothing, and the explaining
    `elif body:` was never reached: `belief` and `opinions` answered `n: 0`
    with `absent: {}` — no sentence at all. Carrying the dict keys made the
    branch reachable, and it then said "carries no `conjectures`" about a
    row carrying an empty one.

    Both halves are pinned here, because the fix for the first created the
    second.
    """
    seeded.set("state", "mind.belief",
               {"json": {"conjectures": {}, "ts": "2026-10-23T08:00:00Z"}},
               writer="test-262c")
    said = domain_views.mind_domain(seeded, "belief")["absent"]["belief.conjectures"]
    assert "EMPTY" in said, said
    assert "carries no" not in said, said

    #: the genuinely missing container keeps the other sentence
    seeded.set("state", "mind.opinions",
               {"json": {"ts": "2026-10-23T08:00:00Z"}}, writer="test-262c")
    said = domain_views.mind_domain(seeded, "opinions")["absent"]["opinions.opinions"]
    assert "carries no `opinions`" in said, said


def test_262c_L_A_SERVED_DOMAIN_DOES_NOT_SAY_IT_IS_NOT_SERVED(seeded):
    """**A ROUTE CANNOT BOTH SERVE AND CLAIM IT DOES NOT.**

    `needs` means "not served yet: ...". `curiosity` and `reverie` are now
    served by the prefix scan their own `needs` lines named, so carrying
    both would be the published-claim fault this amendment keeps fixing --
    this time in the spec rather than in a sentence.

    And a `needs` that DOES survive must point somewhere that answers. Both
    strings used to end "`GET /api/mind/curiosities` is that scan", the
    CENSUS -- counts, never a key. They were RIGHT when task 112 C.6 wrote
    them, because the route that returns the rows did not exist until 262
    added `/api/mind/curiosities/items`; 262 is what made them false, and
    gx10-1 found it by FOLLOWING the sentence rather than reading it.
    """
    from tests.contract.test_console_api import CONTRACT_ROUTES

    served = [n for n, s in domain_views.MIND_DOMAINS.items() if s.get("scan")]
    #: BRIEF 649 SLICE 6: `loom` is reverie's twin, served by the same scan.
    assert sorted(served) == ["curiosity", "loom", "reverie"], served
    for name in served:
        assert not domain_views.MIND_DOMAINS[name].get("needs"), (
            f"{name} is served by a scan and still says it is not")

    #: any surviving `needs` names a route the contract carries
    for name, spec in domain_views.MIND_DOMAINS.items():
        says = spec.get("needs")
        if not says or "GET /api/" not in says:
            continue
        route = says.split("`GET ")[1].split("`")[0]
        assert ("GET", route) in CONTRACT_ROUTES, (name, route)


def test_262c_M_A_SCAN_SERVED_PAGE_SHOWS_THE_ARMS_ITS_WRITER_ARMED(seeded):
    """Built by calling `residents.arm_curiosity`, one per page.

    `mind.curiosity` carries `{top_question, top_salience, ...}` and
    `mind.reverie` carries `last_nightly`; neither has an items list, so
    both pages were blank for their whole lives while the rows they wanted
    sat one key prefix away.
    """
    from mind import residents

    def arm(faculty, arm_id, question):
        return residents.arm_curiosity(
            seeded, now=1_700_000_000.0, faculty=faculty, kind=faculty, arm_id=arm_id,
            question=question, watch_terms=(), refractory_s=60.0)

    from mind.reverie import REVERIE

    #: the arm_id carries the faculty's prefix, as `loom.py:237` builds it
    arm("reverie", f"{REVERIE.prefix}rv1", "what the quiet was for")
    arm("loom", "loom-c1", "whether he slept")

    rev = domain_views.mind_domain(seeded, "reverie")
    assert rev["n"] == 1, rev
    assert rev["items"][0]["text"] == "what the quiet was for"
    assert rev["scan"]["prefix"] == f"curiosity.{REVERIE.prefix}"
    #: the slug keeps the name it carries everywhere else
    assert rev["items"][0]["slug"].startswith("reverie-")

    cur = domain_views.mind_domain(seeded, "curiosity")
    assert cur["n"] == 2, "the wider scan takes both"
    assert cur["scan"]["prefix"] == "curiosity."
