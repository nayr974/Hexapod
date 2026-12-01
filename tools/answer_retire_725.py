#!/usr/bin/env python3
"""Brief 725: the false closings are re-opened.

The live session, 11-29 to 12-01. Two judgements and four raises closed
questions with words of his that did not answer them (bench/725/a3_raises.out,
a7_instances.out; gx10-1 read-only):

* JUDGEMENT 8049078, his 47985 "Tell me all the things you're curious about."
  (05:45:42Z 12-01): 22 questions closed as answered, and 2 siblings with
  them, because the robot's REPLY listed them. A listing request answers
  nothing. No `fact.*` row was filed for any (715's heard-turn guard).
* JUDGEMENT 8048616, his 47981 "Transcribing bot with OU for bot with the O T."
  closed his job's actual name. No fact was filed.
* FOUR RAISES (`agenda.resolve_asked`, his reply inside 60 s) closed the row
  the agenda ITEM named while the line voiced another question: 7873201
  (the line was about Allison), 7877794 (the coastal animal), 7928471 (Slay
  the Spire's Act Two boss), 7989587 (whether he notes the transcriber's
  misses). Each filed a told fact pairing that question with his unrelated
  words.

EACH IS PUT RIGHT BY THE EXISTING PRIMITIVES, with its 725 reason:

* RE-OPENED. There is no re-open route on a curiosity in the live tree (every
  close is `resolve`, `decline` or `told`). Like 716's told, this writes
  through the one primitive every curiosity route writes through
  (`mind.common.cas_row`, writer `mind.curiosity`): `status` open; the close
  kept whole under `reopened` (the answer, its stamp, source, reason and the
  725 reason, the ledger row's id) and, by `decline`'s convention, as
  `answer_was` / `resolved_at_was`; `answer`, `resolved_at`,
  `resolved_source`, `resolved_why` and `resolved_frivolous` leave the row,
  so no reader takes it for answered (`curiosity.answered_by_him`, the
  `answered` guard on every writer of a question). `resolve_via` stays
  `asked`: a question for him. Acts only while the row still holds THAT
  close (resolved, from that turn); a row closed since by anything else is
  left and shown.
* A FACT FROM UNRELATED WORDS IS RETRACTED by the single-fact route
  (`brain.tools.memory._withdraw`, status `retracted` with its `why`; 715's and
  688's route): its words were not his answer to that question.
* A FACT TRUE OF HIM IN ITS OWN RIGHT STAYS, UNLINKED. A told fact holds its
  link to the question three ways: its `question` and `curiosity` fields and
  its text (`Asked "<question>", he said: "<words>"`, `people.told_fact`).
  None can be cut in place without rewriting his row, so the link is removed by
  the supersession route: `people.told_fact` writes his words ALONE (no
  question, no curiosity; his turn as `told_in`), and `_withdraw` marks the
  linked row `superseded`, `superseded_by` the new key. One such:
  47402 "It's kind of the whole experiment to see if there is, you know, uh
  something else inside you." -- what the project is for, to him.

DRY RUN IS THE DEFAULT and opens the store read-only: the FACTS first (each
text and its action), then each key's BEFORE and AFTER. `--apply` writes ONE
ledger row `answer.retire` (source `memory`), then each by its route, then
one render. IDEMPOTENT: a re-opened row no longer holds its close and a
withdrawn fact is left. NOTHING IS DELETED.

USAGE
    tools/answer_retire_725.py [--db PATH] [--apply]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

DB = Path.home() / ".local/share/hexapod/hexapod.db"
EVENT = "answer.retire"
LEDGER_SOURCE = "memory"
WRITER = "tools.answer_retire_725"

LISTING = ("brief 725: closed by judgement 8049078 on his \"Tell me all the things "
           "you're curious about.\" (turn 47985); the robot's reply listed it, his "
           "words answered nothing")
LISTING_SIBLING = LISTING + "; closed with it as the same question"
GARBLE = ("brief 725: closed by judgement 8048616 on his \"Transcribing bot with OU "
          "for bot with the O T.\" (turn 47981), which names no job")

#: key -> (the close it holds: `resolved_source`, reason).
REOPEN: dict[str, tuple[str, str]] = {
    **{f"curiosity.{k}": ("turn:47985", LISTING) for k in (
        "about-alec-alex-does-alec-exist-as-a-separate-pe",
        "about-alec-is-alec-a-real-person-ryan-knows",
        "about-someone-what-is-the-name-of-the-person-i-s",
        "about-alec-alex-is-alec-actually-the-code-review",
        "about-household-real-estate-did-i-actually-take",
        "whether-his-real-work-vocabulary-for-th-287313f7",
        "about-alec-alex-ryan-s-told-rows-describe-alec-a",
        "about-alec-alex-is-the-takeover-fear-a-genuine-c",
        "about-conversational-meta-how-does-alec-define-t",
        "noticed-whether-he-d-tell-me-who-grumpy-8350ea33",
        "whether-the-alec-who-keeps-asking-about-626540f5",
        "whether-the-eighteen-year-old-is-the-sa-85cdb98c",
        "is-grumpy-allison-a-second-person-or-th-a573b87b",
        "whether-he-volunteers-a-brand-name-abou-f6a45bd7",
        "about-magic-the-gathering-what-sleeve-brand-has",
        "ellison-any-the-name-he-corrected-to-on-a8ab451c",
        "about-data-integrity-do-invented-names-like-alec",
        "about-dragon-shield-sleeves-is-the-dislike-for-d",
        "about-exciting-news-allison-is-the-grumpy-alliso",
        "about-ryan-s-feedback-on-my-persona-was-the-pref",
        "about-talking-phone-where-the-white-phone-he-pic",
        "does-he-even-work-on-the-spreadsheet-wi-e69dabc4",
    )},
    **{f"curiosity.{k}": ("turn:47985", LISTING_SIBLING) for k in (
        "about-household-real-estate-when-did-the-thought",
        "where-does-the-white-phone-he-just-pick-39f46b0f",
    )},
    "curiosity.about-his-job-s-actual-name-has-he-mentioned-any": ("turn:47981", GARBLE),
    "curiosity.if-alec-is-the-code-reviewer-on-the-com-f0c48878": (
        "turn:46152",
        "brief 725: raise 7873201 named this row but its line asked about Allison; "
        "his \"No, she's just a another person in the house.\" (turn 46152) answered that"),
    "curiosity.does-he-have-opinions-about-which-of-hi-4d434470": (
        "turn:46178",
        "brief 725: raise 7877794 named this row but its line asked about the coastal "
        "animal; his \"What do you want, robot?\" (turn 46178) answered neither"),
    "curiosity.of-the-things-i-have-written-down-about-59f6c302": (
        "turn:47105",
        "brief 725: raise 7928471 named this row but its line asked about Slay the "
        "Spire's Act Two boss; his \"And then you look it up.\" (turn 47105) answered that"),
    "curiosity.whether-i-believe-in-you-was-said-about-e4ba4259": (
        "turn:47402",
        "brief 725: raise 7989587 named this row but its line asked whether he notes "
        "the transcriber's misses; his turn 47402 answered that"),
}

RETRACT = "retract"
UNLINK = "keep, unlinked"
#: fact key -> (the curiosity it is linked to, its turn, action, reason).
FACTS: dict[str, tuple[str, str, str, str]] = {
    "fact.ryan.state.asked-if-alec-is-the-code-reviewer-on-t-b6bd93ab": (
        "curiosity.if-alec-is-the-code-reviewer-on-the-com-f0c48878", "turn:46152", RETRACT,
        "brief 725: his words were about Allison, not an answer to the Alec question; "
        "the same words stand as his answer on the Allison/Ellison question's fact"),
    "fact.ryan.state.asked-does-he-have-opinions-about-which-50fda37c": (
        "curiosity.does-he-have-opinions-about-which-of-hi-4d434470", "turn:46178", RETRACT,
        "brief 725: \"What do you want, robot?\" answered no question; the line had "
        "asked about the coastal animal"),
    "fact.ryan.state.asked-of-the-things-i-have-written-down-596a08eb": (
        "curiosity.of-the-things-i-have-written-down-about-59f6c302", "turn:47105", RETRACT,
        "brief 725: \"And then you look it up.\" told the robot to look up the Act Two "
        "boss; it is no answer to this question"),
    "fact.ryan.state.asked-whether-i-believe-in-you-was-said-1d45c064": (
        "curiosity.whether-i-believe-in-you-was-said-about-e4ba4259", "turn:47402", UNLINK,
        "brief 725: true of him in its own right (what the project is for, to him), "
        "but not his answer to the \"I believe in you\" question: kept as his words "
        "alone, the linked row superseded"),
}


def _row(store, key: str) -> dict:
    got = store.get("state", key)
    body = got.get("json") if isinstance(got, dict) else None
    return body if isinstance(body, dict) else {}


def _state(body: dict) -> dict:
    """The fields a reader of this row's close reads."""
    return {k: body.get(k) for k in ("status", "answer", "resolved_at", "resolved_source",
                                      "resolved_why", "resolve_via")
            if body.get(k) not in (None, "")}


def holds_close(body: dict, source: str) -> bool:
    """Still closed by THAT turn: resolved, from it."""
    return (str(body.get("status") or "") == "resolved"
            and str(body.get("resolved_source") or "") == source)


def said(fact: dict) -> str:
    """His words out of a told fact's text (`... he said: "<words>"`)."""
    text = str(fact.get("fact") or "")
    mark = 'he said: "'
    at = text.rfind(mark)
    return text[at + len(mark):].rstrip().removesuffix('"') if at >= 0 else ""


def plan(store) -> dict:
    """What `--apply` would do, written nowhere: the facts first, then the keys."""
    from mind.people import FACT_WITHDRAWN

    facts = []
    for key, (cur, turn, action, why) in FACTS.items():
        body = _row(store, key)
        status = str(body.get("status") or "")
        linked = str(body.get("curiosity") or "") == cur and \
            str(body.get("told_in") or "") == turn
        facts.append({"key": key, "text": str(body.get("fact") or ""), "action": action,
                      "his_words": said(body) if action == UNLINK else None,
                      "exists": bool(body), "status": status or None, "why": why,
                      "would_act": bool(body) and linked and status not in FACT_WITHDRAWN})
    keys = []
    for key, (source, why) in REOPEN.items():
        body = _row(store, key)
        act = holds_close(body, source)
        after = {"status": "open", "resolve_via": body.get("resolve_via"),
                 "answer_was": body.get("answer"), "resolved_at_was": body.get("resolved_at"),
                 "reopened": {"why": why, "source": source}} if act else None
        keys.append({"key": key, "question": str(body.get("question") or "")[:160],
                     "exists": bool(body), "before": _state(body), "after": after,
                     "why": why, "would_act": act})
    return {"facts": facts, "keys": keys}


def _reopen(store, key: str, source: str, why: str, *, by: int, now: float) -> bool:
    from mind.common import cas_row, iso

    from mind import curiosity

    def change(row):
        if row is None or not holds_close(row, source):
            return None
        row["reopened"] = {
            "why": why, "by": int(by), "at": iso(now),
            **{k: row.get(k) for k in ("answer", "resolved_at", "resolved_source",
                                       "resolved_why", "resolve_via")}}
        if row.get("answer"):
            row["answer_was"] = row.get("answer")
        if row.get("resolved_at"):
            row["resolved_at_was"] = row.get("resolved_at")
        for field in ("answer", "resolved_at", "resolved_source", "resolved_why",
                      "resolved_frivolous"):
            row.pop(field, None)
        row["status"] = "open"
        row["last_touched_ts"] = now
        return row

    return cas_row(store, key, change, writer=curiosity.ROW_WRITER) is not None


def apply(store, *, now: float | None = None) -> dict:
    """One ledger row, then each fact and key by its route, then one render."""
    from brain.tools.memory import FAMILY, _withdraw
    from mind.common import append_ledger, iso
    from mind.people import FACT_RETRACTED, FACT_SUPERSEDED, told_fact

    from mind import curiosity

    now = time.time() if now is None else now
    todo = plan(store)
    facts = [f for f in todo["facts"] if f["would_act"]]
    keys = [k for k in todo["keys"] if k["would_act"]]
    by = append_ledger(store, LEDGER_SOURCE, {
        "event": EVENT, "at": iso(now), "brief": 725,
        "keys": {k["key"]: k["why"] for k in keys},
        "facts": {f["key"]: f["action"] for f in facts}}, writer=WRITER)
    base = {"event": EVENT, "family": FAMILY, "run_id": None, "session_id": None}
    done_facts = []
    for f in facts:
        if f["action"] == UNLINK:
            _cur, turn, _action, _why = FACTS[f["key"]]
            new = told_fact(store, {}, f["his_words"], curiosity="", source=turn, now=now)
            if not new:
                done_facts.append({"key": f["key"], "done": False})
                continue
            _withdraw(store, FAMILY, f["key"], base, status=FACT_SUPERSEDED,
                      superseded_by=new)
            done_facts.append({"key": f["key"], "done": True, "superseded_by": new})
        else:
            _withdraw(store, FAMILY, f["key"], base, status=FACT_RETRACTED, why=f["why"])
            done_facts.append({"key": f["key"], "done": True})
    done_keys = []
    for k in keys:
        source, why = REOPEN[k["key"]]
        done_keys.append({"key": k["key"],
                          "done": _reopen(store, k["key"], source, why, by=int(by or 0),
                                          now=now)})
    curiosity._render(store, now)
    return {"facts": done_facts, "keys": done_keys}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--apply", action="store_true", help="write (default: dry run)")
    args = ap.parse_args(argv)
    from brain.store import Store

    if not args.apply:
        with Store.open_read_only(args.db) as store:
            out = plan(store)
        print(json.dumps({"dry_run": True,
                          "facts_to_act": sum(f["would_act"] for f in out["facts"]),
                          "keys_to_reopen": sum(k["would_act"] for k in out["keys"]),
                          **out}, indent=1, ensure_ascii=False))
        return 0
    with Store.open(args.db) as store:
        out = apply(store)
    print(json.dumps({"dry_run": False,
                      "facts_done": sum(f["done"] for f in out["facts"]),
                      "keys_reopened": sum(k["done"] for k in out["keys"]),
                      **out}, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
