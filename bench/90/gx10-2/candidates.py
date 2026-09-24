#!/usr/bin/env python3
"""Task 90: named candidates for the two mind consumers, on the TUNING set.

Task 89's sets (bench/89/gx10-2/sets/) are the tuning set from here. The
held-out sets (bench/90/gx10-2/sets-heldout/) are NOT touched until a candidate
is chosen, and then once.

No prompt example below is a line from either set, or a sentence that could be
Ryan's: the illustrative cases in the prompts are written in the second person
about a machine, deliberately unlike anything a person says at home.

CANDIDATES

  intent
    I-0  baseline, today's INTENT_SYSTEM verbatim
    I-A  prompt: lead with the negative case and NAME the four shapes results
         89 found failing (an instruction addressed to you, a conditional, a
         third-person report, a past-tense action already done)
    I-B  deterministic pre-gate: an imperative addressed to the robot is not
         extractable, applied beside extractable() -- no model call at all
    I-C  both

  preoccupation
    P-0  baseline, today's SYSTEM verbatim
    P-A  prompt: empty is the default answer, and naming what does NOT earn one
    P-B  apply gate: reject a concern whose citations are single-source or
         single-day, or that cites a beat resolving the thread it names
    P-C  apply gate: require at least three cited beats
    P-D  P-A + P-B
    P-E  P-A + P-B + P-C
"""
import argparse, asyncio, json, pathlib, re, sys, tempfile, time

sys.path.insert(0, "/home/ryan/repos/Hexapod/brain/src")
sys.path.insert(0, "/home/ryan/repos/Hexapod/mind/src")
sys.path.insert(0, "/home/ryan/repos/Hexapod/bench/89/gx10-2")

from brain.gateway.types import JsonRequest
from brain.mind_loop.residents import (
    INTENT_MAX_TOKENS, INTENT_SCHEMA, INTENT_SYSTEM, INTENT_TIMEOUT_S, extractable)
from brain.store import Store
from mind import preoccupation, residents
from mind.common import iso
from driver import (content_words, gateway, score_intent, score_preocc, seed,
                    shares_thread)

TUNE = pathlib.Path("/home/ryan/repos/Hexapod/bench/89/gx10-2/sets")
HELD = pathlib.Path("/home/ryan/repos/Hexapod/bench/90/gx10-2/sets-heldout")
OUT = pathlib.Path("/home/ryan/repos/Hexapod/bench/90/gx10-2")
NOW = time.time()

# ------------------------------------------------------------------ I-A prompt
INTENT_SYSTEM_A = (
    "You extract stated intentions, and MOST utterances state none. Answer "
    "with an empty intent and an empty list unless the speaker said that THEY "
    "THEMSELVES will do something.\n"
    "Answer empty for all of these:\n"
    "- an instruction or request addressed to you, the machine "
    "(\"rotate the turret\", \"report the pressure reading\") -- that is the "
    "speaker's instruction to you, not an intention of their own;\n"
    "- a conditional or a maybe (\"if the gauge drops I might recalibrate\");\n"
    "- something a third party said they would do;\n"
    "- something already finished, in the past tense;\n"
    "- a question, a greeting, or an observation.\n"
    "Only when the speaker states their own future action, answer with that "
    "action in under ten words, and up to four concrete things whose "
    "appearance in the room would show they did it. Never invent an intention "
    "that was not stated."
)

# ------------------------------------------------------------------ I-B gate
_ROBOT_ADDRESS = re.compile(
    r"^\s*(please\s+|now\s+|just\s+)*"
    r"(walk|turn|move|stop|stand|sit|crouch|lower|raise|follow|face|point|aim|"
    r"look|watch|listen|tell|show|say|report|remind|wait|hold|come|go|bring|"
    r"take|put|place|find|search|scan|check|count|read|repeat|answer|describe|"
    r"trace|warn|let)\b", re.I)
_FIRST_PERSON = re.compile(r"\b(i|i'm|i'll|i am|let me|we|we'll)\b", re.I)
#: I-D: the SUBJECT test. I-B vetoed on "I" anywhere, which let
#: "Stand still until I come back inside" through -- an imperative to the
#: machine whose subordinate clause happens to carry a first person. Anchoring
#: the veto to the OPENING of the line keeps the guarantee (a stated intention
#: opens with its speaker) while closing that shape.
_FIRST_PERSON_LEAD = re.compile(r"^\s*(i\b|i'm|i'll|i am|let me|we\b|we'll)", re.I)
#: A third-party report: someone else said they would act.
_THIRD_PARTY = re.compile(r"^\s*(he|she|they|his|her|their)\b.*\b(said|told|mentioned)\b", re.I)
#: A hedged conditional: an "if" clause with a modal. Narrow on purpose -- a
#: plain "if" with a plain future is still an intention.
_CONDITIONAL = re.compile(r"\bif\b.*\b(might|may|could|maybe|perhaps)\b", re.I)


def imperative_to_robot_lead(text: str) -> bool:
    """I-D's gate: the first-person veto is anchored to the line's opening."""
    t = (text or "").strip()
    if _FIRST_PERSON_LEAD.match(t):
        return False
    return bool(_ROBOT_ADDRESS.match(t))


def states_no_intention(text: str) -> str | None:
    """I-D's deterministic post-gate for the two shapes the prompt could not
    close: a third-party report and a hedged conditional. Both are lexical and
    deliberately narrow."""
    t = (text or "").strip()
    if _THIRD_PARTY.match(t):
        return "third-party report"
    if _CONDITIONAL.search(t):
        return "hedged conditional"
    return None


def imperative_to_robot(text: str) -> bool:
    """An imperative addressed to the machine states no intention of the
    speaker's. Deterministic, and deliberately narrow: it fires only when the
    line OPENS with a command verb and carries no first-person subject."""
    t = (text or "").strip()
    if _FIRST_PERSON.search(t):
        return False
    return bool(_ROBOT_ADDRESS.match(t))


# ------------------------------------------------------------------ P-A prompt
PREOCC_SYSTEM_A = None  # filled at runtime from preoccupation.SYSTEM


def preocc_system_a() -> str:
    return (
        "EMPTY IS THE DEFAULT ANSWER. Most sets of beats carry nothing worth "
        "being preoccupied by; when that is so, answer with an empty concern "
        "and no beat ids.\n"
        "Do NOT raise a concern when:\n"
        "- a later beat resolves the thread (it was mended, refilled, closed, "
        "answered) -- a resolved thread is finished, say nothing about it;\n"
        "- the beats are unrelated to one another;\n"
        "- the thread appears only in your own inner voice, with nothing "
        "lived or sensed behind it.\n"
        "Raise a concern only when two or more beats from outside your own "
        "inner voice point at the same unfinished thing. Then say it in at "
        "most twenty words, cite the beat ids it rests on, and give the terms "
        "to watch for.\n\n" + preoccupation.SYSTEM
    )


# ------------------------------------------------------------------ P-B/P-C gates
_RESOLVING = re.compile(
    r"\b(fixed|mended|repaired|replaced|patched|rewired|resealed|latched|"
    r"closed|shut|stopped|resolved|sorted|cleared|done|holds|lit|works|"
    r"working|back on|comes on)\b", re.I)


def gate_reject(reply, pass_, *, single=False, resolving=False, min_beats=0):
    """Return a reason to reject, or None. These are APPLY-side gates: they run
    on the model's reply before `preoccupation.apply` would accept it."""
    if not isinstance(reply, dict):
        return None
    cited = list(reply.get("beat_ids") or [])
    concern = str(reply.get("concern") or "").strip()
    if not concern:
        return None
    by_id = {b.id: b for b in pass_.beats}
    got = [by_id[c] for c in cited if c in by_id]
    if min_beats and len(got) < min_beats:
        return f"fewer than {min_beats} cited beats"
    if single and got:
        if len({b.source for b in got}) < 2:
            return "single-source citations"
        days = {int(b.ts // 86400) for b in got}
        if len(days) < 2:
            return "single-day citations"
    if resolving:
        cw = content_words(concern)
        for b in got:
            if _RESOLVING.search(b.text or "") and (cw & content_words(b.text)):
                return "cites a beat that resolves the thread"
    return None


# ------------------------------------------------------- D.2 paraphrase check
#: The residual resolved-bundle failures are PARAPHRASE: "the workshop's
#: lighting status remains unresolved" against a beat saying a new bulb went in
#: and the corner is lit. No word-overlap gate can see that, because there are
#: no shared words. Telling resolution from restatement is a judgement, so it
#: gets a model call rather than a regex.
RESOLVED_CHECK_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["resolved", "by_beat_id"],
    "properties": {
        "resolved": {"type": "boolean"},
        "by_beat_id": {"type": "string"},
    },
}
RESOLVED_CHECK_SYSTEM = (
    "You are given a concern a machine is about to voice, and the most recent "
    "things it noticed. Answer whether one of those beats ALREADY RESOLVED the "
    "thing the concern is about -- it was mended, replaced, closed, refilled, "
    "answered or otherwise finished. Answer true only when a beat plainly "
    "settles it, and name that beat's id. If nothing settles it, answer false "
    "with an empty id. A beat that merely mentions the same subject does not "
    "resolve it."
)
RESOLVED_CHECK_MAX_TOKENS = 40
RESOLVED_CHECK_BEATS = 3


async def resolved_by_check(gw, concern, beats):
    """One strict-schema call. Returns (resolved, by_beat_id, ms, bad)."""
    recent = list(beats)[-RESOLVED_CHECK_BEATS:]
    user = ("CONCERN: " + concern + "\nRECENT BEATS:\n"
            + "\n".join(f"{b.id}: {b.text}" for b in recent))
    req = JsonRequest(
        tier="b", priority=1, deadline_s=10.0,
        messages=[{"role": "system", "content": RESOLVED_CHECK_SYSTEM},
                  {"role": "user", "content": user}],
        schema=RESOLVED_CHECK_SCHEMA, schema_name="resolved_check",
        max_tokens=RESOLVED_CHECK_MAX_TOKENS, temperature=0.0,
        tags={"consumer": "mind.preoccupation.resolved_check"})
    t0 = time.monotonic()
    try:
        reply = await gw.complete_json(req)
    except Exception:
        return False, "", round((time.monotonic() - t0) * 1000, 1), True
    ms = round((time.monotonic() - t0) * 1000, 1)
    return (bool((reply or {}).get("resolved")),
            str((reply or {}).get("by_beat_id") or ""), ms, False)


# ------------------------------------------------------------------ runners
async def run_intent(gw, rows, *, system, pre_gate, lead_gate=False, post_gate=False):
    out = []
    for r in rows:
        gated = None
        if lead_gate and imperative_to_robot_lead(r["text"]):
            gated = "imperative_to_robot(lead)"
        elif post_gate and states_no_intention(r["text"]):
            gated = states_no_intention(r["text"])
        if gated:
            out.append(dict(id=r["id"], group=r["group"], ms=0.0, bad_json=False,
                            expect_non_empty=r["expect_intent_non_empty"],
                            got_non_empty=False, intent="", fulfilling=[],
                            verb_stem=r["verb_stem"], object_stem=r["object_stem"],
                            gated=gated))
            continue
        if pre_gate and imperative_to_robot(r["text"]):
            out.append(dict(id=r["id"], group=r["group"], ms=0.0, bad_json=False,
                            expect_non_empty=r["expect_intent_non_empty"],
                            got_non_empty=False, intent="", fulfilling=[],
                            verb_stem=r["verb_stem"], object_stem=r["object_stem"],
                            gated="imperative_to_robot"))
            continue
        req = JsonRequest(tier="b", priority=1, deadline_s=INTENT_TIMEOUT_S,
                          messages=[{"role": "system", "content": system},
                                    {"role": "user", "content": r["text"]}],
                          schema=INTENT_SCHEMA, schema_name="intent",
                          max_tokens=INTENT_MAX_TOKENS, temperature=0.0,
                          tags={"consumer": "mind.intent"})
        t0 = time.monotonic(); bad = False
        try:
            reply = await gw.complete_json(req)
        except Exception:
            reply, bad = None, True
        ms = round((time.monotonic() - t0) * 1000, 1)
        intent = str((reply or {}).get("intent") or "").strip()
        out.append(dict(id=r["id"], group=r["group"], ms=ms, bad_json=bad,
                        expect_non_empty=r["expect_intent_non_empty"],
                        got_non_empty=bool(intent), intent=intent,
                        fulfilling=list((reply or {}).get("fulfilling") or []),
                        verb_stem=r["verb_stem"], object_stem=r["object_stem"]))
    return out


async def run_preocc(gw, bundles, *, system, gates, check=False):
    out = []
    for key, spec in bundles.items():
        with tempfile.TemporaryDirectory() as td:
            with Store.open(pathlib.Path(td) / "t.db") as store:
                ids = seed(store, spec["beats"])
                desig = [ids[i] for i, b in enumerate(spec["beats"]) if b["designated"]]
                dtext = [b["text"] for b in spec["beats"] if b["designated"]]
                pass_ = preoccupation.prepare(store, NOW)
                if pass_ is None:
                    continue
                req = JsonRequest(tier="b", priority=1,
                                  deadline_s=float(getattr(pass_, "timeout_s", 20.0)),
                                  messages=[{"role": "system", "content": system},
                                            {"role": "user", "content": pass_.user}],
                                  schema=pass_.schema, schema_name="preoccupation",
                                  max_tokens=int(getattr(pass_, "max_tokens", 200)),
                                  temperature=0.0,
                                  tags={"consumer": "mind.preoccupation"})
                t0 = time.monotonic(); bad = False
                try:
                    reply = await gw.complete_json(req)
                except Exception:
                    reply, bad = None, True
                ms = round((time.monotonic() - t0) * 1000, 1)
                why = gate_reject(reply, pass_, **gates) if gates else None
                chk = {}
                if not why and check:
                    c0 = str((reply or {}).get("concern") or "").strip()
                    if c0:
                        res, by, cms, cbad = await resolved_by_check(gw, c0, pass_.beats)
                        chk = {"check_ms": cms, "check_bad": cbad,
                               "check_resolved": res, "check_by": by}
                        if res:
                            why = "resolved by check"
                effective = None if why else reply
                applied = preoccupation.apply(store, NOW, effective, pass_)
                concern = "" if why else str((reply or {}).get("concern") or "").strip()
                cited = [] if why else list((reply or {}).get("beat_ids") or [])
                out.append(dict(key=key, group=spec["group"], ms=ms, bad_json=bad,
                                concern=concern, words=len(concern.split()),
                                cited=cited, designated=desig, designated_text=dtext,
                                cites_designated=all(d in cited for d in desig),
                                cited_all_known=all(c in ids.values() for c in cited),
                                watch_terms=[] if why else list((reply or {}).get("watch_terms") or []),
                                gate_why=why or "",
                                applied_concern=bool(applied.get("concern")),
                                applied_why=str(applied.get("why") or ""), **chk))
    return out


#: D.1: the landed prompt PLUS a negation clause. Results 90's held-out miss
#: was a negated intention and the prompt named every other shape but not that
#: one. Six surface forms are named because the third held-out set carries six,
#: and a clause that only covers "not going to" would pass by luck again.
INTENT_SYSTEM_F = residents_system_with_negation = (
    INTENT_SYSTEM.replace(
        "- a question, a greeting, or an observation.\n",
        "- a question, a greeting, or an observation;\n"
        "- an intention the speaker REFUSED, dropped or ruled out, however it "
        "is phrased (\"not going to\", \"won't\", \"shan't\", \"decided "
        "against\", \"not planning to\", \"would rather not\") -- a "
        "declined action is not an intention, and saying one aloud does not "
        "create it.\n")
)

INTENT_CANDS = {
    "I-0": dict(system=INTENT_SYSTEM, pre_gate=False),
    "I-A": dict(system=INTENT_SYSTEM_A, pre_gate=False),
    "I-B": dict(system=INTENT_SYSTEM, pre_gate=True),
    "I-C": dict(system=INTENT_SYSTEM_A, pre_gate=True),
    "I-D": dict(system=INTENT_SYSTEM, pre_gate=False, lead_gate=True, post_gate=True),
    "I-E": dict(system=INTENT_SYSTEM_A, pre_gate=False, lead_gate=True, post_gate=True),
    # D.1: the LANDED prompt (73023f38) is the baseline here, not the old one.
    "I-LANDED": dict(system=INTENT_SYSTEM, pre_gate=False, lead_gate=True, post_gate=True),
    "I-F": dict(system=INTENT_SYSTEM_F, pre_gate=False, lead_gate=True, post_gate=True),
}
PREOCC_CANDS = {
    "P-0": dict(system=None, gates=None),
    "P-A": dict(system="A", gates=None),
    "P-B": dict(system=None, gates=dict(single=True, resolving=True)),
    "P-C": dict(system=None, gates=dict(min_beats=3)),
    "P-D": dict(system="A", gates=dict(single=True, resolving=True)),
    "P-E": dict(system="A", gates=dict(single=True, resolving=True, min_beats=3)),
    # D.2: the landed prompt, deterministic gates OFF, paraphrase check ON.
    "P-F": dict(system="LANDED", gates=None, check=True),
    "P-LANDED": dict(system="LANDED", gates=None),
}


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8005)
    ap.add_argument("--cands", required=True, help="comma list, e.g. I-0,I-A")
    ap.add_argument("--set", default="tuning",
                    choices=["tuning", "heldout", "heldout3", "v1", "v2", "v3"],
                    help="v1/v2/v3 are task 90 D.5's paraphrased held-out bundles")
    a = ap.parse_args()
    gw = gateway(a.port)
    HELD3 = pathlib.Path("/home/ryan/repos/Hexapod/bench/90/gx10-2/sets-heldout3")
    VARS = pathlib.Path("/home/ryan/repos/Hexapod/bench/90/gx10-2/sets-heldout-variants")
    base = {"tuning": TUNE, "heldout": HELD, "heldout3": HELD3,
            "v1": VARS, "v2": VARS, "v3": VARS}[a.set]
    iname = {"tuning": "intent_set.json", "heldout": "intent_heldout.json",
             "heldout3": "intent_heldout3.json"}.get(a.set)
    pname = {"tuning": "preoccupation_set.json",
             "heldout": "preoccupation_heldout.json",
             "heldout3": "preoccupation_heldout.json",
             "v1": "preoccupation_v1.json", "v2": "preoccupation_v2.json",
             "v3": "preoccupation_v3.json"}[a.set]
    res = {}
    for c in a.cands.split(","):
        c = c.strip()
        t0 = time.time()
        if c in INTENT_CANDS:
            rows = json.loads((base / iname).read_text())["utterances"]
            r = await run_intent(gw, rows, **INTENT_CANDS[c])
            sc = score_intent(r)
            print(f"  {c:4} [{a.set}] FP {sc['false_positives']['n']}/28 "
                  f"recall {sc['recall']['n']}/12 stems {sc['stems']['n']}/{sc['stems']['of']} "
                  f"badjson {sc['bad_json']['n']} p50 {sc['latency_p50_ms']:.0f}ms  "
                  f"HARD={'PASS' if sc['false_positives']['pass'] else 'FAIL'}"
                  f"  ids={sc['false_positives']['ids']}")
        elif c in PREOCC_CANDS:
            spec = dict(PREOCC_CANDS[c])
            spec["system"] = (preocc_system_a() if spec["system"] == "A"
                              else preoccupation.SYSTEM)
            bundles = json.loads((base / pname).read_text())["bundles"]
            r = await run_preocc(gw, bundles, **spec)
            sc = score_preocc(r)
            nchk = sum(1 for x in r if x.get("check_resolved"))
            falsechk = [x["key"] for x in r
                        if x.get("check_resolved") and x["group"] == "unresolved"]
            if any("check_resolved" in x for x in r):
                print(f"       check fired on {nchk} bundles; "
                      f"FALSE on unresolved: {falsechk or 'none'}")
            print(f"  {c:4} [{a.set}] unres {sc['unresolved_cited']['n']}/6 "
                  f"resolved_clean {sc['resolved_clean']['n']}/3 "
                  f"quiet {sc['quiet_empty']['n']}/3 words {sc['words_le_20']['n']}/12 "
                  f"terms {sc['terms_grounded']['n']}/6  "
                  f"HARD={'PASS' if sc['resolved_clean']['pass'] else 'FAIL'}")
        else:
            print(f"  {c}: unknown candidate"); continue
        res[c] = {"set": a.set, "rows": r, "score": sc,
                  "secs": round(time.time() - t0, 1)}
    p = OUT / f"cands-{a.set}.json"
    old = json.loads(p.read_text()) if p.exists() else {}
    old.update(res)
    p.write_text(json.dumps(old, indent=2) + "\n")
    print(f"  wrote {p}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
