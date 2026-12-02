"""BRIEF 738 (1): a thought is never filed as a fact about a person, and never
reads "he said".

The 737 audit (docs/results/737-the-inner-life-audit.md, "Standing that
changes as a thought moves"): 103 `fact.ryan.*` rows of standing thought were
filed on his page (`pages.file` had no standing check), and 27 of the week's
129 thought-facts were worded as his statement. One, 8004854, rested on an
OVERHEARD turn (47706): "he said 'three more plates to print' and that one is
'designed for C'" -- heard became told in the fact's words, a question was
put to him on it (48955) and he said "I literally have no idea what you're
talking about."

Now: the one filer refuses a fact of standing thought or heard on a person's
page, his or anyone's; an inner pass's fact worded as his statement is kept
only when it cites a turn of his (voice or web); the row says which pass
wrote it.
"""

from __future__ import annotations

import dataclasses
import json

import pytest
from brain.store import Store
from brain.tools import ToolContext
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig
from brain.tools.registry import ToolRegistry

from mind import interests, pages, people

pytestmark = pytest.mark.asyncio

NOW = 1_764_500_000.0
IV_SESSION = "reachy-iv"
#: The live row's words (fact 8004854, from the store 12-02), cut.
PLATES = ("Ryan's 3D printer is running as of Nov 30: he said \"three more plates to "
          "print\" and that one is \"designed for C\".")
OVERHEARD = "three more plates to print, and that one is designed for C"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "thoughts-738.db") as opened:
        yield opened


def _registry() -> ToolRegistry:
    return ToolRegistry([*memory_tool.build(dataclasses.replace(ToolsConfig.from_env({})))])


def _pass_ctx(store, run_id="r738-pass", kind="quiet_pressure"):
    """The context the engine hands a tool on an inner-life pass; its
    `pass_kind` only where the context has the field (so the defects, not a
    missing field, are what the pre-738 code fails on)."""
    extra = ({"pass_kind": kind} if "pass_kind" in {f.name for f in dataclasses.fields(
        ToolContext)} else {})
    return ToolContext(store=store, session_id=IV_SESSION, run_id=run_id, read_only=True,
                       turn_source="inner_life", **extra)


def _turn(store, text, source, session="reachy"):
    return store.append("turns", {"session_id": session, "role": "user", "text": text,
                                  "source": source, "run_id": f"r-{source}-{len(text)}"},
                        writer="test.738")


async def _remember(store, ctx, **args):
    return (await _registry().execute("remember_fact", json.dumps(args), ctx)).result


def _filed(store, page):
    return [r["json"] for r in store.query("ledger", where={"source": pages.LEDGER_SOURCE})
            if isinstance(r.get("json"), dict) and r["json"].get("event") == pages.EV_FILED
            and r["json"].get("page") == page]


# ------------------------------------------------------------ the one filer


@pytest.mark.parametrize("standing", [pages.THOUGHT, pages.HEARD])
async def test_the_filer_refuses_a_thought_or_heard_fact_on_his_page_and_anyones(store,
                                                                                 standing):
    his = pages.empty_page(pages.PRIMARY, name="Ryan", kind=interests.KIND_PERSON)
    hers = pages.empty_page(pages.person_id("Allison"), name="Allison",
                            kind=interests.KIND_PERSON)
    for page in (his, hers):
        assert not pages.file(store, page, f"fact.{page['id']}.state.x", kind=pages.K_FACT,
                              via=pages.VIA_WRITER, standing=standing, now=NOW)
        assert pages.members(page) == []


async def test_a_told_fact_is_still_filed_there_and_a_thought_on_a_subject_page(store):
    his = pages.empty_page(pages.PRIMARY, name="Ryan", kind=interests.KIND_PERSON)
    assert pages.file(store, his, "fact.ryan.pref.tea", kind=pages.K_FACT,
                      via=pages.VIA_WRITER, standing=pages.TOLD, now=NOW)
    printing = pages.empty_page("printing", name="3D printing")
    assert pages.file(store, printing, "fact.ryan.state.plates", kind=pages.K_FACT,
                      via=pages.VIA_WRITER, standing=pages.THOUGHT, now=NOW)


async def test_a_pass_fact_about_him_reaches_his_page_no_more(store):
    """The route the 103 took: `remember_fact` on a pass, filed the same
    minute (`pages.file_fact`). His page stands (minted by a fact he told)."""
    told = await _remember(store, ToolContext(store=store, session_id="reachy",
                                              run_id=None or "r738-his",
                                              turn_source="voice"),
                           who="Ryan", fact="Ryan drinks his tea black.", kind="pref")
    assert told["ok"] is True, told
    assert [r["ref"] for r in _filed(store, pages.PRIMARY)] == [told["key"]]
    got = await _remember(store, _pass_ctx(store), who="Ryan", kind="state",
                          fact="Ryan seems to print in the evenings, after work.")
    assert got["ok"] is True, got
    assert got["key"] not in [r["ref"] for r in _filed(store, pages.PRIMARY)]


# -------------------------------------------------------- "he said", in code


async def test_a_thought_worded_as_his_statement_on_an_overheard_turn_is_refused(store):
    """8004854's shape: worded as his, its only ground the room overheard."""
    heard = _turn(store, OVERHEARD, "overheard")
    got = await _remember(store, _pass_ctx(store), who="Ryan", kind="state", fact=PLATES)
    assert got["ok"] is False and "turn of his" in got["error"], got
    #: Citing the overheard turn by its id does not make it his.
    cited = await _remember(store, _pass_ctx(store), who="Ryan", kind="state",
                            fact=f"{PLATES} (turn {heard})")
    assert cited["ok"] is False, cited
    assert not [r for r in store.query("state", where={"key": {"like": "fact.ryan.%"}})]


async def test_worded_as_his_and_citing_his_turn_is_kept(store):
    his = _turn(store, "the guitar is mostly decoration", "voice")
    got = await _remember(store, _pass_ctx(store), who="Ryan", kind="state",
                          fact=f"Ryan said the guitar is mostly decoration (turn {his}).")
    assert got["ok"] is True, got


async def test_a_thought_worded_as_its_own_is_kept_and_says_which_pass_wrote_it(store):
    got = await _remember(store, _pass_ctx(store, kind="conversation_ended"), who="Ryan",
                          kind="state", fact="I think his printer runs most evenings.")
    assert got["ok"] is True, got
    row = store.get("state", got["key"])["json"]
    assert row["standing"] == pages.THOUGHT
    assert row["source"]["pass"] == "run:r738-pass"
    assert row["source"]["kind"] == "conversation_ended"


@pytest.mark.parametrize("text,his", [
    ("Ryan said the raw potato snack was a test subject.", True),
    ("He told me on 2026-11-28 that he started calling me butter bot.", True),
    ("Asked about the antenna, Ryan answered \"extra heating for winter\".", True),
    ("The mini-grid is the power station - his own words.", True),
    ("I think the printer runs most evenings.", False),
    ("Ryan watches YouTube videos about buying a used Audi TT.", False),
])
async def test_worded_as_his(text, his):
    assert people.worded_as_his(text) is his


# ------------------------------------------------------------- the repair


def _tool():
    import importlib.util
    import pathlib

    path = pathlib.Path(__file__).resolve().parents[2] / "tools" / "repair_738_thoughts.py"
    spec = importlib.util.spec_from_file_location("repair_738_thoughts", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _as_filed_before_738(store, page, ref, standing, text=""):
    """A filing the pre-738 filer made: its `page.filed` row and the member."""
    row = {"event": pages.EV_FILED, "page": page["id"], "ref": ref, "kind": pages.K_FACT,
           "via": pages.VIA_WRITER, "words": [], "standing": standing,
           "at": NOW, "ts": "2026-11-30T12:00:00.000Z", "text": text}
    store.append("ledger", {"source": pages.LEDGER_SOURCE, "json": row}, writer="test.738")
    page["members"] = [*pages.members(page), pages._member_of(row)]
    pages.save_page(store, page, now=NOW)


async def test_the_repair_unfiles_the_thoughts_on_person_pages_and_marks_his_said(store):
    heard = _turn(store, OVERHEARD, "overheard")
    his = pages.empty_page(pages.PRIMARY, name="Ryan", kind=interests.KIND_PERSON)
    hers = pages.empty_page(pages.person_id("Allison"), name="Allison",
                            kind=interests.KIND_PERSON)
    subject = pages.empty_page("printing", name="3D printing")
    plates = "fact.ryan.state.plates"
    store.set("state", plates, {"json": {"who": "ryan", "fact": PLATES, "kind": "state",
                                         "standing": "thought", "provenance": "inferred",
                                         "source": {"pass": "run:r1",
                                                    "rows": [f"turn:{heard}"]}}},
              writer="test.738")
    store.set("state", "fact.ryan.pref.tea", {"json": {
        "who": "ryan", "fact": "Ryan drinks his tea black.", "kind": "pref"}}, writer="t")
    _as_filed_before_738(store, his, plates, pages.THOUGHT, PLATES)
    _as_filed_before_738(store, his, "fact.ryan.pref.tea", pages.TOLD)
    _as_filed_before_738(store, hers, "fact.allison.state.x", pages.HEARD)
    _as_filed_before_738(store, subject, plates, pages.THOUGHT, PLATES)

    tool = _tool()
    dry = tool.plan(store)
    assert dry["counts"] == [1, 1, 1], dry
    with pytest.raises(SystemExit):
        tool.apply(store, expect=(2, 1, 1), dry=dry, now=NOW + 60)
    out = tool.apply(store, expect=(1, 1, 1), dry=dry, now=NOW + 60)
    assert (out["unfiled"], out["marked"]) == (2, 1)
    rows = [r for r in store.query("ledger", where={"source": "memory"})
            if (r.get("json") or {}).get("event") == tool.EVENT]
    assert len(rows) == 1
    held, _ = pages.membership(pages.series(store))
    assert set(held[pages.PRIMARY]) == {"fact.ryan.pref.tea"}
    assert pages.person_id("Allison") not in held or not held[pages.person_id("Allison")]
    assert plates in held["printing"], "a thought on a subject page stays"
    row = store.get("state", plates)["json"]
    assert row[people.NOT_HIS_STATEMENT_FIELD]["ledger"] == rows[0]["id"]
    assert row["fact"] == PLATES and row.get("status") is None, "kept, never rewritten"
    assert memory_tool.thought_mark(row) == people.NOT_HIS_STATEMENT_MARK
    assert tool.plan(store)["counts"] == [0, 0, 0], "a second run offers nothing"
