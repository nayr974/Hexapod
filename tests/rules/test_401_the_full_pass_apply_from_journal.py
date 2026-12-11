"""DECISION 401: `tools/catch_up_930_taste_cull.py --apply-pass JOURNAL` applies
the 945 full pass's journal with NO MODEL CALL: the caught retired by row
(`taste_origin.retire`), the states of its own moved (`circumstance.move`), a
row both caught and a state retired, not moved; the five targets corrected by
name on every row (taste, concept twin, opinion) and never retired; the rest
left exactly as they are. A dry run by default (read-only); the apply refused
while the brain is active and when its counts differ from the dry run's; a
second dry run after the apply shows zeros."""

from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path

import pytest
from brain.mind_loop.loop import MindConfig
from brain.store import Store

from mind import becoming, circumstance, taste

ROOT = Path(__file__).resolve().parents[2]
SESSION = MindConfig().session_id
NOW = time.time()
C = taste.CONCEPT_PREFIX


def tool():
    path = ROOT / "tools/catch_up_930_taste_cull.py"
    spec = importlib.util.spec_from_file_location("catch_up_930_taste_cull", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class NoModel:
    """The gateway stub: any call is a failure of the test."""

    def __getattr__(self, name):
        raise AssertionError(f"a model call was made ({name})")


def result(origin="own", target_is="thing", shown="liking"):
    return {"origin": origin, "grounds": [], "why": f"{origin} {target_is}",
            "refused": "", "target_is": target_is, "own_ground_found": "yes",
            "shown_sign": shown, "target_named": ""}


def synthesize(path: Path, journal: Path) -> None:
    with Store.open(path) as store:
        state = taste.empty_state()
        day = taste.iso(NOW)[:10]
        ref = store.append("turns", {"session_id": SESSION, "role": "assistant",
                                     "text": "a line"}, writer="test")
        for words in ("jazz", "kettle", "rain", "being called richie"):
            taste.note(state, words, "topic", 0.8, "verdict", now=NOW, turn_id=ref,
                       label=words)
        for words, label in (("being left alone", "being left alone"),
                             ("the dark", "the dark"),
                             ("the best option", "the best option"),
                             ("being called richie", "being called Richie")):
            taste.note_concept(state, words, now_date=day, felt=0.7, moment_id=ref,
                               label=label, gloss=f"I like {words}")
        taste.save(store, state)
        ops = becoming.opinions_load(store)
        becoming.opinion_add(ops, "being called Richie", kind="opinion", subject="reachy",
                             stance=0.6, summary="I like being called Richie",
                             source="verdict", date=day, ref=ref)
        becoming.opinion_add(ops, "rain", kind="opinion", subject="reachy", stance=0.5,
                             summary="I like rain", source="verdict", date=day, ref=ref)
        becoming.opinions_save(store, ops)
    lines = {
        "taste\tjazz": result("caught"),
        "taste\tkettle": result(shown="disliking"),          # opposed: left
        "taste\train": result(shown="none"),                  # none shown: left
        "opinion\train": result(),
        f"taste\t{C}being left alone": result(target_is="state", shown="disliking"),
        f"taste\t{C}the dark": result("caught", "state"),     # retired, not moved
        f"taste\t{C}the best option": result(target_is="unclear"),  # left
        #: one of the five: the pass calls the opinion caught and the twin a state.
        "taste\tbeing called richie": result(),
        f"taste\t{C}being called richie": result(target_is="state"),
        "opinion\tbeing called richie": result("caught"),
    }
    journal.write_text("".join(json.dumps({"key": k, "result": r}) + "\n"
                               for k, r in lines.items()))


def rows(db: Path) -> tuple[dict, dict]:
    with Store.open_read_only(db) as store:
        return taste.load(store)["targets"], becoming.opinions_load(store)["opinions"]


def dry(mod, db, journal, capsys, monkeypatch) -> dict:
    monkeypatch.setattr(mod, "gateway_from", lambda args: NoModel())
    assert mod.main(["--db", str(db), "--apply-pass", str(journal)]) == 0
    return json.loads(capsys.readouterr().out)


def test_the_dry_run_counts_by_kind_with_no_model_call_and_the_five_before(
        tmp_path, capsys, monkeypatch):
    mod = tool()
    db, journal = tmp_path / "t401.db", tmp_path / "full.jsonl"
    synthesize(db, journal)
    before = rows(db)
    out = dry(mod, db, journal, capsys, monkeypatch)
    assert out["dry_run"] is True
    counts = out["counts"]
    assert counts["retire"] == {"ungated": 0, "gated-": 0, "gated+": 1, "concept": 1,
                                "opinion": 0}, counts
    assert counts["move"] == {"ungated": 0, "gated-": 0, "gated+": 0, "concept": 2,
                              "opinion": 0}, counts
    assert sum(counts["correct"].values()) == 3, counts
    five = {(r["what"], r["key"]) for r in out["five_before"]}
    assert five == {("taste", "being called richie"), ("taste", C + "being called richie"),
                    ("opinion", "being called richie")}
    assert all(r["sign"] == "+" and r["retired"] is False for r in out["five_before"])
    assert rows(db) == before, "a dry run writes nothing"


def test_the_apply_retires_moves_and_corrects_by_row(tmp_path, capsys, monkeypatch):
    mod = tool()
    db, journal = tmp_path / "t401.db", tmp_path / "full.jsonl"
    synthesize(db, journal)
    targets0, ops0 = rows(db)
    plan = tmp_path / "dry.json"
    plan.write_text(json.dumps(dry(mod, db, journal, capsys, monkeypatch)))
    with pytest.raises(SystemExit, match="refused"):
        mod.run_apply_pass(str(db), str(journal), apply=True, now=NOW, expect=str(plan),
                           active=lambda: "active")
    out = mod.run_apply_pass(str(db), str(journal), apply=True, now=NOW, expect=str(plan),
                             active=lambda: "inactive")
    assert out["applied"]["retired"] == {"taste": 2, "opinion": 0, "skipped": 0}, out
    assert out["applied"]["moved"] == {"taste": 2, "opinion": 0, "felt": 2, "skipped": 0}
    targets, ops = rows(db)
    #: (a) caught: retired by row, history kept.
    assert targets["jazz"][taste.RETIRED]["origin"] == "caught"
    #: (b) both caught and a state: retired, not moved.
    dark = targets[C + "the dark"][taste.RETIRED]
    assert dark["origin"] == "caught" and not dark.get("moved_to")
    assert targets[C + "being left alone"][taste.RETIRED]["moved_to"] == circumstance.STATE
    #: (c) the five: corrected on the taste, its twin and the opinion; never retired.
    richie = targets["being called richie"]
    assert richie["charge"] < 0 and not taste.retired(richie)
    assert richie["sign_was"]["charge"] == targets0["being called richie"]["charge"]
    twin = targets[C + "being called richie"]
    assert twin["charge"] < 0 and all(r["felt"] < 0 for r in twin["receipts"])
    assert twin[taste.RETIRED]["moved_to"] == circumstance.STATE, "a state: moved too"
    op = ops["being called richie"]
    assert op["stance"] < 0 and op["status"] == "active" and not op.get("retired")
    assert op["sign_was"]["stance"] == ops0["being called richie"]["stance"]
    with Store.open_read_only(db) as store:
        feel = circumstance.load(store)["feelings"]["being called richie"]
        assert feel["sign"] == -1, "moved under its corrected sign"
        led = [r["json"] for r in store.query("ledger", where={"source": "taste"})]
        led = [x if isinstance(x, dict) else json.loads(x) for x in led]
        assert sum(1 for x in led if x.get("event") == "sign_corrected") == 3
    #: (d) the none-shown, the unclear and the opposed: exactly as they were.
    for key in ("rain", "kettle", C + "the best option"):
        assert targets[key] == targets0[key], key
    assert ops["rain"] == ops0["rain"]
    assert all(r["sign"] == "-" for r in out["five_after"])


def test_the_apply_refuses_when_its_counts_differ_from_the_dry_run(
        tmp_path, capsys, monkeypatch):
    mod = tool()
    db, journal = tmp_path / "t401.db", tmp_path / "full.jsonl"
    synthesize(db, journal)
    before = rows(db)
    got = dry(mod, db, journal, capsys, monkeypatch)
    got["counts"]["retire"]["gated+"] += 1
    plan = tmp_path / "dry.json"
    plan.write_text(json.dumps(got))
    with pytest.raises(SystemExit, match="refused"):
        mod.run_apply_pass(str(db), str(journal), apply=True, now=NOW, expect=str(plan),
                           active=lambda: "inactive")
    assert rows(db) == before, "aborted before the first write"


def test_a_second_dry_run_after_the_apply_shows_zeros(tmp_path, capsys, monkeypatch):
    mod = tool()
    db, journal = tmp_path / "t401.db", tmp_path / "full.jsonl"
    synthesize(db, journal)
    plan = tmp_path / "dry.json"
    plan.write_text(json.dumps(dry(mod, db, journal, capsys, monkeypatch)))
    mod.run_apply_pass(str(db), str(journal), apply=True, now=NOW, expect=str(plan),
                       active=lambda: "inactive")
    again = dry(mod, db, journal, capsys, monkeypatch)
    for what in ("retire", "move", "correct"):
        assert sum(again["counts"][what].values()) == 0, again["counts"]
