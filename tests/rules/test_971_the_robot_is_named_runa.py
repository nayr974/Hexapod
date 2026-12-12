"""BRIEF 971 (decision 416): the robot is renamed Runa.

Ryan: "after the taste work - before the vision model test - we are going to
rename the robot to Runa". One source (`mind.robot_name`, re-exported by
`brain.turn.fixups`): `CANONICAL_NAME` is "Runa" and `FORMER_NAME` "Reachy";
every list that names the robot derives from those two. It still answers to
the old name (`DEFAULT_WAKE_NAMES`, behind `BRAIN_WAKE_NAMES`).

What STAYS is held by `test_what_stays_stays`: the session ids `reachy` and
`reachy-iv`, the subject key `reachy` and `fact.reachy.*`, the Reachy Mini SDK
and daemon names, the briefing's user agent.

Every clock derives from a row the rig seeds; no date literal, no sleep.
"""

from __future__ import annotations

import dataclasses
import io
import pathlib
import re
import tokenize

import pytest
from brain.turn import Admission, fixups
from brain.turn import gates as gates_mod
from brain.turn.gates import GateConfig, name_in

from tests.rules.test_520_his_answer_to_the_robots_question_is_his_turn import gate_rows

ROOT = pathlib.Path(__file__).resolve().parents[2]
#: The one module allowed to spell either name in code.
SOURCE = ROOT / "mind" / "src" / "mind" / "robot_name.py"

_FORMER = re.compile(r"\breachy\b", re.I)
_CURRENT = re.compile(r"\bruna\b", re.I)
#: What may follow or precede the former name and leave it something other
#: than the robot's name: the SDK, the daemon, the inner-life session, the
#: briefing's user agent, the subject's fact keys.
_STAY_AFTER = re.compile(r"(?:[-_ ]mini\b|-iv\b|/1\.0|-mini-daemon)", re.I)
_STAY_BEFORE = re.compile(r"fact\.$", re.I)
#: A bare "reachy" literal is the session id or the subject key when its line
#: or the two before it say so.
_ID_CONTEXT = re.compile(r"session|subject", re.I)

#: THE STAYS LIST for literals no pattern above can tell apart: (file, words
#: on the line). Each is a quote of history or the product, never the robot's
#: name in use.
STAYS: tuple[tuple[str, str], ...] = (
    # A3, 2026-07-09 and 2026-05-23: dated quotes in a knob's description.
    ("brain/src/brain/gateway_voice/gates.py", "(\\\"Hey, Reachy.\\\" at avg_rms=662)"),
    # The session id, in the command line's help.
    ("brain/src/brain/app.py", "default session id (contract: reachy)"),
    # The kit's product name, in the residents' rule.
    ("brain/src/brain/mind_loop/residents.py", "thousands of kits are called Reachy"),
)
#: Prompt lines that may name the former name: the product, the subject key,
#: and the lines that say it is the former name.
_PROMPT_STAY = re.compile(
    r"Reachy Mini|Reachy Body Controls|`reachy`|former name|was called Reachy", re.I)
#: A record of where the prompt files came from, not a prompt.
PROMPT_RECORDS = {"PROVENANCE.md"}


def _literals(path: pathlib.Path):
    """(line, text) of every string literal that is not a docstring."""
    src = path.read_text()
    toks = list(tokenize.generate_tokens(io.StringIO(src).readline))
    fmid = getattr(tokenize, "FSTRING_MIDDLE", -1)
    for i, tok in enumerate(toks):
        if tok.type not in (tokenize.STRING, fmid):
            continue
        j = i - 1
        while j >= 0 and toks[j].type in (tokenize.NL, tokenize.COMMENT):
            j -= 1
        if tok.type == tokenize.STRING and (
                j < 0 or toks[j].type in (tokenize.NEWLINE, tokenize.INDENT,
                                          tokenize.DEDENT)):
            continue  # a docstring
        yield tok.start[0], tok.string


def _code_offences() -> list[str]:
    out: list[str] = []
    for top in ("brain", "mind"):
        for path in sorted((ROOT / top / "src").rglob("*.py")):
            if path == SOURCE:
                continue
            rel = str(path.relative_to(ROOT))
            lines = path.read_text().splitlines()
            for line, text in _literals(path):
                if _CURRENT.search(text):
                    out.append(f"{rel}:{line}: {text[:80]}")
                for m in _FORMER.finditer(text):
                    if _STAY_AFTER.match(text, m.end()) or _STAY_BEFORE.search(
                            text[:m.start()]):
                        continue
                    if text.strip("'\"") in ("reachy", "reachy-iv") and _ID_CONTEXT.search(
                            " ".join(lines[max(0, line - 3):line])):
                        continue
                    whole = lines[line - 1] if line - 1 < len(lines) else ""
                    if any(rel == f and words in whole for f, words in STAYS):
                        continue
                    out.append(f"{rel}:{line}: {text[:80]}")
    return out


def test_one_source_no_robot_name_literal_outside_the_two_constants():
    """SEEN TO FAIL on main: 30-odd literals ("Reachy" in the reply gate's
    prompt, the stop words, `DEFAULT_WAKE_NAMES`, overheard's copy ...)."""
    assert _code_offences() == []


def test_the_prompts_and_the_console_name_it_runa():
    out = []
    for path in sorted((ROOT / "prompts").glob("*.md")):
        if path.name in PROMPT_RECORDS:
            continue
        for n, line in enumerate(path.read_text().splitlines(), 1):
            if _FORMER.search(line) and not _PROMPT_STAY.search(line):
                out.append(f"{path.name}:{n}: {line[:80]}")
    html = (ROOT / "console" / "index.html").read_text().splitlines()
    for n, line in enumerate(html, 1):
        if _FORMER.search(line) and not _STAY_AFTER.search(line):
            out.append(f"console/index.html:{n}: {line.strip()[:80]}")
    assert out == []
    identity = (ROOT / "prompts" / "IDENTITY.md").read_text()
    assert "**Name:** Runa" in identity
    assert "I'm Runa" in identity
    assert "Reachy until 2026-12-12" in identity and "Reachy Mini" in identity
    assert "your former name" in (ROOT / "prompts" / "TOOLS.md").read_text()


def test_the_two_constants_and_what_derives_from_them():
    from brain.context import history
    from brain.turn import enrolment_wake

    from mind import overheard

    assert fixups.CANONICAL_NAME == "Runa"
    assert fixups.FORMER_NAME == "Reachy"
    # The old mishearings keep mapping to the former name.
    assert fixups.apply("Hey Richie") == "Hey Reachy"
    assert set(fixups.WAKE_NAMES) >= {"Runa", "Reachy", "Richie", "Reggie"}
    assert gates_mod.DEFAULT_WAKE_NAMES == ("Runa", "Reachy", "Reggie")
    assert GateConfig().all_names[:2] == ("runa", "reachy")
    assert overheard.ROBOT_NAMES == GateConfig().addressing_openers
    assert enrolment_wake.is_robot_name("Runa") and enrolment_wake.is_robot_name("Reachy")
    assert history.DEFAULT_ROBOT_LABEL == "runa"
    assert "a robot named Runa" in gates_mod.FLOOR_CLASSIFY_SYS
    assert gates_mod.FLOOR_CLASSIFY_SYS.count("Reachy") == 1
    assert "its former name, Reachy" in gates_mod.FLOOR_CLASSIFY_SYS


def test_its_new_name_is_still_a_page_subject():
    """The land gate's 972 reds: the subject filter (`interests._WORKINGS_RE`)
    took the new name with the former one, so the live name page `runa` was
    no longer carded. An ADDRESS word, yes; a page SUBJECT, still. SEEN TO
    FAIL with `NAMES_ALT` in the filter."""
    from mind import interests

    assert interests.is_subject("Runa") and not interests.is_workings("Runa")
    assert interests.is_workings("Reachy itself")


def test_runa_is_refused_as_a_persons_name():
    from brain.tools import reserved_names

    words = {reserved_names.squeeze(e.word) for e in reserved_names.ROBOT_NAMES}
    assert {"runa", "reachy"} <= words


def test_no_new_mishearing_is_seeded():
    """'rune' and 'ruin' are his words; nothing rewrites them."""
    assert fixups.apply("a rune, a ruin") == "a rune, a ruin"
    assert not name_in("a rune, a ruin", GateConfig().all_names)


@pytest.fixture
def store(tmp_path):
    from brain.store import Store

    with Store.open(tmp_path / "bench-971.db") as handle:
        yield handle


@pytest.mark.asyncio
@pytest.mark.parametrize("text", ["Runa, what time is it?", "Reachy, what time is it?",
                                  "Hey Runa, are you there?"])
async def test_a_call_by_either_name_passes_the_voice_gate(store, text):
    """SEEN TO FAIL on main for "Runa": the line was overheard, not admitted."""
    from tests.rules.test_671_with_nobody_in_view_only_a_call_wakes_it import alone

    rig = alone(store)
    #: The rig's stack with the LIVE default wake names (359's rig pins its own).
    rig.stack.config = dataclasses.replace(rig.stack.config,
                                           wake_names=GateConfig().wake_names)
    assert await rig.say(text) is not Admission.DROPPED
    assert gate_rows(store)[-1]["admit"] is True


def test_what_stays_stays():
    from brain.body import server as body_server
    from brain.integrations import briefing

    from mind import becoming, interests

    assert body_server.DEFAULT_SESSION_ID == "reachy"
    assert becoming.LIVE_SESSION == "reachy"
    assert "reachy-iv" in (ROOT / "mind/src/mind/becoming.py").read_text()
    assert "reachy" in becoming.OPINION_SUBJECTS
    assert interests.TASTE_SUBJECT == "reachy"
    assert briefing.USER_AGENT == "Reachy/1.0 (briefing cache)"
    assert "a fact about `reachy`" in (ROOT / "prompts" / "AGENTS.md").read_text()
    assert "## Reachy Body Controls" in (ROOT / "prompts" / "TOOLS.md").read_text()


# ------------------------------------------------ the stored rows the rename settles

#: The live goals' titles (gx10-1, read 12-12); their stored ids are the slug.
GOAL_TITLES = (
    "generate unique name candidates for Reachy",
    "identify preferred nickname variant",
    "determine ryan's current stance on the name owlbot",
    "clarify the meaning of 'rune' as a people",
)


def _tool():
    import importlib.util

    path = ROOT / "tools/catch_up_971_rename.py"
    spec = importlib.util.spec_from_file_location("catch_up_971_rename", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _seed(db: pathlib.Path) -> float:
    """The name ask told, the four name goals active and one other, the self
    page; the clock is the store's own (no date literal)."""
    import time as _time

    from brain.store import Store

    from mind import asked, goals, pages

    now = _time.time()
    with Store.open(db) as handle:
        item = {"id": "t55029", "what": "I was wondering if you might think about it.",
                "subject": "a new name for itself", "state": asked.TOLD,
                "asked_at": now - 3600.0, "told_at": now - 600.0, "his": []}
        asked.cas_update(handle, asked.STATE, [lambda row: row.setdefault(
            asked.ITEMS, []).append(dict(item))], writer=asked.WRITER, shape=asked._shape)
        state = goals.load(handle)
        for title in (*GOAL_TITLES, "identify the boat game"):
            goals.mint(state, title=title, now=now)
        goals.save(handle, state, now=now)
        page = pages.empty_page("self", name="self")
        assert pages.file(handle, page, "fact.reachy.self.owl", kind=pages.K_FACT,
                          via=pages.VIA_KEY, standing=pages.TOLD, now=now, dirty=False)
        page.update(gist="I am a small owl-shaped robot.", summary="Me.",
                    card_at=now - 60.0, dirty=False)
        pages.save_page(handle, page, now=now)
    return now


def test_the_rename_tool_closes_the_name_rows_and_writes_one_memory(tmp_path, monkeypatch):
    """SEEN TO FAIL on main: no tool (and no `asked.answer`, no
    `goals.close_resolved`). The dry run names seven changes and writes
    nothing; the apply is refused while the brain is active and for a wrong
    `--expect`, then closes the ask as ANSWERED with his words, the four goals
    as resolved, marks the self page due and writes one memory row; a second
    dry run finds nothing left. Nothing is deleted."""
    from brain.store import Store

    from mind import asked, goals, pages

    db = tmp_path / "971-tool.db"
    now = _seed(db)
    tool = _tool()
    assert tool.GOAL_IDS == tuple(goals.goal_id(t) for t in GOAL_TITLES)

    dry = tool.dry(str(db))
    assert dry["count"] == 7, dry
    assert dry["ask"]["state"] == asked.TOLD
    assert [g["id"] for g in dry["goals"]] == list(tool.GOAL_IDS)
    assert dry["page"] == {"page": "self", "dirty": False, "blocked": False}
    from mind import page_cards

    with Store.open_read_only(db) as handle:
        assert not page_cards.wants_card(pages.load_page(handle, "self"), now)
    assert "Runa" in dry["moment"]["text"] and "2026-12-12" in dry["moment"]["text"]

    monkeypatch.setattr(tool, "brain_active", lambda: "active")
    with pytest.raises(SystemExit, match="refused"):
        tool.apply(str(db), expect=7, now=now)
    monkeypatch.setattr(tool, "brain_active", lambda: "inactive")
    with pytest.raises(SystemExit, match="7 found"):
        tool.apply(str(db), expect=6, now=now)

    got = tool.apply(str(db), expect=7, now=now)
    assert got["ask"] == asked.ANSWERED and got["goals"] == list(tool.GOAL_IDS)
    assert got["page"] == "due" and got["moment"]

    with Store.open_read_only(db) as handle:
        item = asked.by_key(handle, "asked.t55029")
        assert item["state"] == asked.ANSWERED
        assert item[asked.ANSWERED_WORDS] == tool.HIS_WORDS
        assert "rename the robot to Runa" in asked.state_words(item)
        assert not asked.workable(item)
        state = goals.load(handle)
        archived = {g["id"]: g for g in state.get("archived") or ()}
        for ident in tool.GOAL_IDS:
            assert archived[ident]["status"] == goals.DONE
            assert "Runa" in archived[ident]["came_to"]
        assert [g["id"] for g in state["goals"]] == [goals.goal_id("identify the boat game")]
        assert pages.load_page(handle, "self")["dirty"] is True
        moments = [r for r in handle.query("ledger", where={"source": "memory"})
                   if '"rename_971"' in str(r.get("json"))
                   or (isinstance(r.get("json"), dict)
                       and r["json"].get("source") == "rename_971")]
        assert len(moments) == 1
    assert tool.dry(str(db))["count"] == 0
