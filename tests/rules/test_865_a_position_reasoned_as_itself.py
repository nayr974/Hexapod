"""BRIEF 865: a position is reasoned by the robot as itself.

Decision 373 (Ryan, on O1's two bare calls: "I don't like that neutral
reasoner"); `docs/architecture/personality.md` 5.3 and audit row 7.2. The
FORM call opens with the soul the mull carries, then what it cares about on
the subject, then `FORM_SYSTEM` in its own first person; it is shown its own
earlier thinking on the page as [m] rows beside the sources [r]. The TEST
call opens with the same soul. AMENDMENT (decision 373, second part): both
carry how it is right now, SHORT and before the rows, never cited; the mood
word at forming is stored (`formed_mood`).

Also pinned here (the 12-07 live finding, 293 re-armed rows in ten minutes):
a pass that ends "none" for ANY reason does not re-arm while the page's
source hosts are those it had at the try; a new host re-arms it.

The model is a scripted stub: no Tier A call. Every stamp is the store's
own (`H.wall`).
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from brain.context import bootstrap
from brain.mind_loop import position_pass
from brain.store import Store
from mind.common import iso, write_state

from mind import goals, interests, mood, pages
from mind import position as P
from tests.rules import pages_harness as H

SUBJECT = "Heat pumps"
ROW_A = "Air-source heat pumps keep a COP above two at minus fifteen."
ROW_B = "A field study measured lower bills after a heat pump replaced oil."
OWN_NOTE = "I keep coming back to how quiet the new units are at night."
TOLD_VIEW = "I think heat pumps are a scam sold to people who never run the numbers."
SOUL_TEXT = "# SOUL.md\n\n## Who I Am\nI'm a small owl sized robot and I like quiet rooms."
NUANCE = "after the door slammed twice"
WHY = "he left without a word"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-865.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _fresh():
    P.forget_want()
    P._RUNNING.clear()
    P._BACKOFF.clear()
    yield
    P.forget_want()
    P._RUNNING.clear()
    P._BACKOFF.clear()


class Script:
    def __init__(self, form: Any = None, test: Any = None) -> None:
        self.replies = {"position_form": form, "position_test": test}
        self.calls: list[dict[str, Any]] = []

    async def __call__(self, messages, schema, *, schema_name, consumer, max_tokens):
        self.calls.append({"messages": list(messages), "name": schema_name})
        return self.replies[schema_name]

    def call(self, name: str) -> list[dict[str, str]]:
        return next(c["messages"] for c in self.calls if c["name"] == name)


async def one_search(query: str) -> list[dict[str, str]]:
    return [{"text": "Cold snaps push heat pumps onto resistance strips.",
             "url": "https://critic.example.net/x"}]


def _soul_section() -> str:
    f = bootstrap.BootstrapFile(name="SOUL", path=bootstrap.pathlib.Path("SOUL.md"),
                                text=SOUL_TEXT)
    return bootstrap.soul_section([f])


def _form(refs=(("r1", "m1"), ("r2",)), **over: Any) -> dict:
    out = {"verdict": P.A_VIEW, "claim": "I think heat pumps are worth it in the cold.",
           "reasons": [{"text": f"reason {n}", "refs": list(r)} for n, r in enumerate(refs, 1)],
           "against": {"text": "cold snaps; the COP data says otherwise", "refs": ["s1"]},
           "would_change": "a winter where the COP fell under one"}
    out.update(over)
    return out


def _page(store, at: float) -> str:
    seed = H.his_turn(store, f"tell me about {SUBJECT.lower()}")
    state = interests.load(store)
    interests.touch(state, SUBJECT, source=interests.SOURCE_THEME, ref=f"turn:{seed}", now=at)
    interests.assign_ids(state)
    interests.save(store, state, now=at)
    entry = interests.find(interests.load(store), SUBJECT)
    page = pages.empty_page(entry[interests.ID_FIELD], name=SUBJECT)
    pages.save_page(store, page, now=at)
    return page["id"]


def _finding(store, pid: str, text: str, url: str, *, at: float) -> str:
    goal = H.goal(store, f"read about {text[:20]}", subject=SUBJECT, at=at)
    out = goals.record_lookup(store, goal["id"], {"run_id": "r-865", "found": [
        {"kind": "DETAIL", "text": text, "source": url}]}, now=at, by="test")
    key = goals.finding_key(goal["id"], int(out["finding"]))
    page = pages.load_page(store, pid)
    assert pages.file(store, page, key, kind=pages.K_FINDING, via=pages.VIA_KEY,
                      standing=pages.FOUND, now=at, text=text)
    pages.save_page(store, page, now=at)
    return key


def _filed(store, pid: str, ref: str, *, kind: str, standing: str, at: float,
           text: str = "") -> None:
    page = pages.load_page(store, pid)
    assert pages.file(store, page, ref, kind=kind, via=pages.VIA_KEY, standing=standing,
                      now=at, text=text)
    pages.save_page(store, page, now=at)


def _heat_pumps(store, at: float, *, told: bool = True) -> str:
    pid = _page(store, at)
    _finding(store, pid, ROW_A, "https://www.energy.example.com/a", at=at)
    _finding(store, pid, ROW_B, "https://research.example.org/b", at=at)
    _filed(store, pid, "note:own-1", kind=pages.K_NOTE, standing=pages.THOUGHT, at=at,
           text=OWN_NOTE)
    if told:
        tid = f"t{H.his_turn(store, TOLD_VIEW)}"
        _filed(store, pid, tid, kind=pages.K_TURN, standing=pages.TOLD, at=at)
    return pid


def _mood(store, *, valence: float, arousal: float, tag: str = "") -> None:
    """A mood row with a LONG line: an episode's nuance, a why and the
    "again and again" cause, as `mood.derive` writes them."""
    row = {"valence": valence, "arousal": arousal, "suggested_emotion": tag,
           "why": WHY, "episodes": {tag: {"intensity": 0.6, "nuance": NUANCE}} if tag else {},
           "mood_line": mood.mood_line(
               valence=valence, arousal=arousal, lean=["sad"], why=WHY,
               episode=(tag, NUANCE) if tag else None, trend=mood.TREND_SETTLING,
               cause=mood.CAUSE_AGAIN)}
    assert write_state(store, mood.STATE, row, writer=mood.WRITER)


def _run(store, pid: str, script: Script, **kw: Any) -> dict:
    kw.setdefault("self_block", _soul_section)
    return asyncio.run(P.run(store, pid, ask=script, search=one_search, **kw))


# ------------------------------------------------------------ FORM as itself


def test_form_opens_with_the_soul_and_shows_its_own_thinking_as_m_rows(store) -> None:
    at = H.wall(store)
    pid = _heat_pumps(store, at)
    script = Script(form={**_form(), "verdict": P.TOO_THIN})
    _run(store, pid, script)
    system, user = (m["content"] for m in script.call("position_form"))
    assert system.startswith("## SOUL.md\n# SOUL.md") and "small owl" in system
    assert system.endswith(P.FORM_SYSTEM)
    assert "I am working out what I think" in P.FORM_SYSTEM
    #: Its interest on the subject, as who it is, between soul and rules.
    assert P.CARE_HEAD in system and f"I am interested in {SUBJECT}" in system
    assert system.index("small owl") < system.index(P.CARE_HEAD) \
        < system.index("I am working out")
    assert OWN_NOTE in user and "[m1]" in user and ROW_A in user and "[r1]" in user
    #: His telling is never shown, as a row of either kind.
    assert "scam" not in user and "scam" not in system


def test_a_reply_citing_m_and_two_sites_is_stored(store) -> None:
    at = H.wall(store)
    pid = _heat_pumps(store, at)
    out = _run(store, pid, Script(form=_form(), test={"arguments": [], "claim": ""}))
    assert out["outcome"] == P.HELD, out
    held = pages.load_page(store, pid)[P.FIELD]
    assert "note:own-1" in held["reasons"][0]["refs"] and len(held["hosts"]) == 2


@pytest.mark.parametrize("refs", [(("m1",), ("m1",)), (("r1", "m1"), ("r1",))])
def test_reasons_on_m_alone_or_one_site_are_refused(store, refs) -> None:
    at = H.wall(store)
    pid = _heat_pumps(store, at)
    out = _run(store, pid, Script(form=_form(refs=refs)))
    assert out["outcome"] == "none" and out["why"] == P.WHY_ONE_HOST, out
    assert pages.load_page(store, pid).get(P.FIELD) is None


def test_a_ref_to_a_taste_or_state_line_is_discarded(store) -> None:
    rows = [{"token": "r1", "ref": "f:a", "hosts": ["a.example.com"]},
            {"token": "r2", "ref": "f:b", "hosts": ["b.example.org"]}]
    hits = [{"token": "s1", "url": "https://critic.example.net/x"}]
    #: A cite of a care line or the mood (no token) is no cite: the reason
    #: keeping only it is dropped, the one beside a row keeps the row.
    reply = _form(refs=((f"I am interested in {SUBJECT}",), ("r1", "Mood: sad"), ("r2",)))
    got, why = P.read_form(reply, rows, hits)
    assert why == "" and [r["refs"] for r in got["reasons"]] == [["f:a"], ["f:b"]]
    got, why = P.read_form(_form(refs=(("taste",), ("r1",))), rows, hits)
    assert got is None and why == P.WHY_FEW_REASONS


# ------------------------------------------------------------ TEST as itself


def test_the_test_call_carries_the_soul_and_no_name(store) -> None:
    at = H.wall(store)
    pid = _heat_pumps(store, at)
    script = Script(form=_form(), test={"arguments": [], "claim": ""})
    _run(store, pid, script)
    system, user = (m["content"] for m in script.call("position_test"))
    assert system.startswith("## SOUL.md") and system.endswith(P.TEST_SYSTEM)
    assert TOLD_VIEW in user
    assert "Ryan" not in user and "he said" not in user.lower()
    tid = next(m["ref"] for m in pages.load_page(store, pid)["members"]
               if m["kind"] == pages.K_TURN)
    assert tid not in user


# -------------------------------------------- AMENDMENT: how it is right now


def test_short_state_lines_come_before_the_rows_and_nothing_after_but_the_other_side(
        store) -> None:
    at = H.wall(store)
    pid = _heat_pumps(store, at)
    _mood(store, valence=0.05, arousal=0.30, tag="sad")
    script = Script(form={**_form(), "verdict": P.TOO_THIN})
    _run(store, pid, script)
    user = script.call("position_form")[1]["content"]
    short = mood.short_line(mood.read_state(store, mood.STATE))
    assert short.startswith("Mood: sad; underneath,")
    assert P.STATE_HEAD in user and short in user
    assert user.index(P.STATE_HEAD) < user.index(short) < user.index("Rows you read:")
    #: The long line's cause notes and its history are absent.
    assert NUANCE not in user and WHY not in user and mood.CAUSE_AGAIN not in user
    tail = user[user.index("The other side"):]
    assert tail.splitlines()[1:] == ["[s1] (critic.example.net) Cold snaps push heat pumps "
                                     "onto resistance strips."]


def test_a_different_mood_is_a_different_prompt_and_the_same_checks(store) -> None:
    at = H.wall(store)
    pid = _heat_pumps(store, at)
    prompts, outs = [], []
    for valence, arousal, tag in ((0.05, 0.30, "sad"), (0.55, 0.60, "")):
        _mood(store, valence=valence, arousal=arousal, tag=tag)
        P.forget_want()
        page = pages.load_page(store, pid)
        page[P.FIELD] = None
        pages.save_page(store, page, now=at)
        script = Script(form=_form(refs=(("m1",), ("r1",))))
        outs.append(_run(store, pid, script))
        prompts.append(script.call("position_form")[1]["content"])
    assert prompts[0] != prompts[1]
    assert [o["why"] for o in outs] == [P.WHY_ONE_HOST, P.WHY_ONE_HOST]


def test_formed_mood_is_stored_with_the_position(store) -> None:
    at = H.wall(store)
    pid = _heat_pumps(store, at)
    _mood(store, valence=0.05, arousal=0.30, tag="sad")
    _run(store, pid, Script(form=_form(), test={"arguments": [], "claim": ""}))
    assert pages.load_page(store, pid)[P.FIELD]["formed_mood"] == "sad"


def test_the_brains_state_lines_are_the_turn_blocks_short(store) -> None:
    at = H.wall(store)
    _mood(store, valence=0.05, arousal=0.30, tag="sad")
    store.set("state", "rest", {"json": {"w": 0.4, "resting": False, "depth": 0.6,
                                         "ts": at}}, writer="gates.rest")
    lines = position_pass.state_lines(store, at)
    assert lines[0] == mood.short_line(mood.read_state(store, mood.STATE)) \
        + " · Rest: heavy-lidded."
    assert all(NUANCE not in x and mood.CAUSE_AGAIN not in x for x in lines)


# ------------------------------------------------------------ the launcher


class _Gateway:
    def __init__(self) -> None:
        self.requests: list[Any] = []

    async def complete_json(self, req):
        self.requests.append(req)
        return {"verdict": P.A_FACT, "claim": "", "reasons": [],
                "against": {"text": "", "refs": []}, "would_change": ""}


def test_the_launcher_opens_both_calls_with_the_minds_soul(store) -> None:
    at = H.wall(store)
    pid = _heat_pumps(store, at)

    class Mind:
        pass

    mind = Mind()
    mind.gateway, mind.music_tool, mind.soul = _Gateway(), None, _soul_section

    class Inner:
        pass

    inner = Inner()
    inner.store, inner.mind = store, mind
    asyncio.run(position_pass.held_position(inner, at, [f"{P.WANT_KIND}:{pid}"]))
    (req,) = mind.gateway.requests
    assert req.messages[0]["content"].startswith(_soul_section())


# ------------------------------------- 12-07: a "none" does not re-arm itself


@pytest.mark.parametrize("reply", [{**_form(), "verdict": P.TOO_THIN}, {},
                                   {**_form(), "verdict": P.A_FACT}])
def test_a_pass_ending_none_is_not_wanted_until_a_new_host(store, reply) -> None:
    at = H.wall(store)
    pid = _heat_pumps(store, at)
    assert P.want(store, at, fresh=True) == pid
    out = _run(store, pid, Script(form=reply))
    assert out["outcome"] == "none", out
    assert P.want(store, at + 1.0, fresh=True) == ""
    later = at + 60.0
    _finding(store, pid, "A third site measured the hum.", "https://third.example.net/c",
             at=later)
    assert P.want(store, later + 1.0, fresh=True) == pid


def test_a_tried_mark_with_no_hosts_on_a_page_with_hosts_holds(store) -> None:
    """The 12-07 mark: hosts [] (a pre-863c step 1), the page's sources on
    two hosts. RED on 4032c70a3: `set(hosts) <= set([])` is false, so the
    page was wanted on every tick."""
    at = H.wall(store)
    pid = _heat_pumps(store, at)
    page = pages.load_page(store, pid)
    page[P.TRIED_FIELD] = {"why": P.WHY_ONE_HOST, "hosts": [], "ts": iso(at + 1.0)}
    pages.save_page(store, page, now=at + 1.0)
    assert P.want(store, at + 2.0, fresh=True) == ""
    later = at + 60.0
    _finding(store, pid, "A third site measured the hum.", "https://third.example.net/c",
             at=later)
    assert P.want(store, later + 1.0, fresh=True) == pid
