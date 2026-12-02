"""Brief 737: the inner-life audit (read-only measurement, uncollected bench script).

Reads the dumps taken from gx10-1's read-only store (see bench/737/QUERIES.sql)
and writes, per faculty, every output of the week with its grounds, standing and
fate (bench/737/outputs/<faculty>.jsonl), the fixed sample (every k-th output so
that twelve are quoted, bench/737/samples.md) and the counts (bench/737/numbers.json).

usage: python3 bench/737/audit.py <dump_dir> <out_dir>
"""
from __future__ import annotations

import collections
import datetime
import json
import re
import sys

DUMP, OUT = sys.argv[1], sys.argv[2]
C = collections.Counter
WIN0, WIN1 = "2026-11-25T18:19:39", "2026-12-02T18:19:40"


def t2s(ts: str) -> float:
    return datetime.datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()


L = json.load(open(f"{DUMP}/ledger.json"))
for r in L:
    try:
        r["j"] = json.loads(r["json"])
    except Exception:
        r["j"] = {}
    if not isinstance(r["j"], dict):
        r["j"] = {}
    r["e"] = r["j"].get("event", "")
LID = {r["id"]: r for r in L}
for r in json.load(open(f"{DUMP}/beats.json")):
    r["j"] = json.loads(r["json"])
    r["e"] = r["j"].get("event", "")
    LID.setdefault(r["id"], r)
ST = {r["key"]: r for r in json.load(open(f"{DUMP}/state.json"))}
for r in ST.values():
    try:
        r["j"] = json.loads(r["json"])
    except Exception:
        r["j"] = {}
T = json.load(open(f"{DUMP}/turns.json"))
TID = {t["id"]: t for t in T}
for t in json.load(open(f"{DUMP}/turns_old.json")):
    TID.setdefault(t["id"], t)
CH = json.load(open(f"{DUMP}/chains.json"))


def ev(e, writer=None, source=None):
    return [r for r in L if r["e"] == e and (writer is None or r["writer"] == writer)
            and (source is None or r["source"] == source)]


# ---------------------------------------------------------------- standing
def turn_standing(t):
    if t is None:
        return "unknown"
    if t["session_id"] == "reachy-iv" or t.get("source") in ("inner_life", "iv_proposal",
                                                             "iv_proposal_deliver"):
        return "thought"
    if t["role"] == "assistant":
        return "said"          # the robot's own line, not his ground
    return {"voice": "told", "web": "told", "overheard": "heard"}.get(t.get("source"), "thought")


def ledger_standing(r):
    if r is None:
        return "unknown"
    j = r["j"]
    if r["source"] == "perception" or r["e"].startswith(("scene", "sev")):
        return "seen"
    if r["e"] == "mark_moment":
        if j.get("session_id") == "reachy":
            return "told"
        return "thought"        # inner_life*, reflect, rest (dozes), loom, tool calls in reachy-iv
    return "thought"


def beat(b):
    """'t123' / 'm456' / 'l789' -> (ref, standing, ts)"""
    if not isinstance(b, str) or len(b) < 2 or not b[1:].isdigit():
        return (str(b), "unknown", None)
    n = int(b[1:])
    if b[0] == "t":
        t = TID.get(n)
        return (b, turn_standing(t), t and t["ts"])
    r = LID.get(n)
    return (b, ledger_standing(r), r and r["ts"])


SUB_CITE = {"his_turn": "told", "overheard": "heard", "inner_life": "thought", "ended": "told",
            "sev": "seen", "look": "seen", "enter": "seen", "leave": "seen", "reappear": "seen",
            "activity": "seen", "deviation": "seen", "track": "seen", "soma": "thought"}


def finding_standing(src):
    s = str(src).lower()
    if "http" in s or re.search(r"\.(com|org|ca|net)\b|wikipedia|web_", s):
        return "found"
    if re.search(r"recall|memory|record|finding|ledger|fact|my notes", s):
        return "thought"
    if re.search(r"turn|conversation|his words|he said", s):
        return "told"
    if re.search(r"camera|scene|frame|vlm|look|room model|saw|sight", s):
        return "seen"
    return "unknown"


# ------------------------------------------------------- rubric (code-countable)
MACHINERY = re.compile(
    r"nowhere in my|in my (memory|record|notes|findings|ledger)|my (record|records) (hold|show|has)|"
    r"neither candidate|no record|nothing in my|the lookup|my search|search(es)? (came|come) back|"
    r"came back empty|could not (find|confirm|read|verify)|couldn.t (find|confirm|verify)|"
    r"transcri|my (camera|describer|tools?|prompt|pipeline)|the describer|recall tool|my own (line|words|record)|"
    r"I made (it|that|the whole thing) up|misread|mis-heard|misheard", re.I)


def machinery(text):
    return bool(MACHINERY.search(text or ""))


def stale(out_ts, grounds, days=2.0):
    ts = [g[2] for g in grounds if g[2]]
    if not ts or not out_ts:
        return False
    return t2s(out_ts) - max(t2s(x) for x in ts) > days * 86400


def only_heard_thought(grounds):
    st = [g[1] for g in grounds if g[1] != "unknown"]
    return bool(st) and all(s in ("heard", "thought", "said") for s in st)


# ------------------------------------------------------------------ fates
filed_by_ref = collections.defaultdict(list)
for r in ev("page.filed"):
    filed_by_ref[r["j"].get("ref")].append((r["j"].get("page"), r["j"].get("standing")))
opp_by_key = C(r["j"].get("key") for r in ev("curiosity.opportunity"))
notmine = {r["j"]["key"] for r in ev("curiosity.not_his")}
drop_kind = {}
chains_by_key = collections.defaultdict(list)
for c in CH:
    if c.get("key"):
        chains_by_key[c["key"]].append(c)
REPLY = {}
try:
    sys.path.insert(0, f"{OUT}")
    from reply_codes import R as REPLY  # noqa: E402
except Exception:
    pass
for c in CH:
    c["reply"] = REPLY.get(c.get("reply_turn"), "none") if c.get("outcome") == "spoken" else None
agenda_keys = set()
for r in ev("agenda.cooled") + ev("agenda.taken_up"):
    agenda_keys.add(r["j"].get("family"))
for r in ev("agenda.source_closed"):
    agenda_keys.add(r["j"].get("topic"))
for k, r in ST.items():
    if k.startswith("curiosity.") and (r["j"].get("resolve_via") in ("ask him",) or r["j"].get("ask_kind")):
        agenda_keys.add(k)


def curiosity_fate(k):
    s = ST.get(k, {}).get("j", {})
    ch = chains_by_key.get(k, [])
    spoken = [c for c in ch if c["outcome"] == "spoken"]
    f = {
        "status": s.get("status"),
        "resolve_via": s.get("resolve_via"),
        "resolved_why": (s.get("resolved_why") or "")[:60],
        "resolved_source": s.get("resolved_source"),
        "archived_why": s.get("archived_why"),
        "opportunities": opp_by_key.get(k, 0),
        "worked": len(s.get("details") or []),
        "agenda": bool(ch) or k in agenda_keys,
        "raised": len(ch),
        "spoken": len(spoken),
        "replies": [c["reply"] for c in spoken],
        "not_his": k in notmine,
        "filed": sorted({p for p, _ in filed_by_ref.get(k, [])}),
    }
    rs = f["resolved_source"] or ""
    f["resolved_kind"] = (
        None if f["status"] != "resolved" else
        "denied" if f["not_his"] else
        "settled-by-his-words" if "settled" in f["resolved_why"] else
        "answered-by-him" if rs.startswith("turn:") else
        "searched" if "http" in rs else "other")
    return f


def fate_bucket(f):
    """one fate per output, first match wins, in the brief's order of reach"""
    if f.get("spoken"):
        return "spoken"
    if f.get("agenda"):
        return "agenda"
    if f.get("status") == "resolved":
        return "resolved:" + str(f.get("resolved_kind"))
    if f.get("worked") or f.get("opportunities"):
        return "worked/opportunity only"
    if f.get("filed"):
        return "filed only"
    return "nowhere"


outputs = {}

# ---------------------------------------------------------------- mull
il_by_run = {r["j"].get("run_id"): r for r in ev("mind.inner_life") if r["j"].get("run_id")}
fed_runs = {r["j"]["ref"].split(":", 1)[1] for r in ev("interests.fed")
            if str(r["j"].get("ref", "")).startswith("mind.inner_life.mull:")}
moments_by_at = collections.defaultdict(list)
for r in ev("mark_moment"):
    moments_by_at[r["j"].get("at")].append(r)
mull = []
for r in ev("mind.inner_life.mull"):
    j = r["j"]
    if not j.get("ran") or j.get("left") == "nothing":
        continue
    eff = (il_by_run.get(j.get("run_id")) or {}).get("j", {}).get("effects") or {}
    mom = moments_by_at.get(j.get("ts"), [])
    filed = sorted({p for m in mom for p, _ in filed_by_ref.get(f"l{m['id']}", [])})
    f = {"left": j.get("left"), "mood": bool(eff.get("FEEL")),
         "question": bool(eff.get("WONDER")) or j.get("left") == "question",
         "advanced": bool(eff.get("DETAIL") or eff.get("RESOLVE")) or j.get("left") in ("finding", "step", "goal"),
         "agenda": bool(eff.get("IDEA")), "interest": j.get("run_id") in fed_runs,
         "filed": filed, "effects_recorded": bool(eff)}
    mull.append({"id": r["id"], "ts": r["ts"], "about": j.get("about"), "text": j.get("detail"),
                 "grounds": [("wants:" + ",".join(j.get("wants") or []), "not recorded", None)],
                 "fate": f})
outputs["mull"] = mull

# --------------------------------------------------------- subconscious
sub = []
for r in ev("subconscious.thought"):
    j = r["j"]
    if j.get("kind") == "nothing":
        continue
    gr = []
    for c in j.get("cites") or []:
        st = SUB_CITE.get(c.get("kind"), "unknown")
        ts = None
        if c.get("table") == "turns" and TID.get(c.get("id")):
            ts = TID[c["id"]]["ts"]
        elif LID.get(c.get("id")):
            ts = LID[c["id"]]["ts"]
        gr.append((f"{c.get('table')}:{c.get('id')}:{c.get('kind')}", st, ts))
    eff = j.get("effect") or {}
    att = eff.get("attention") or {}
    f = {"kind": j.get("kind"), "strength": j.get("strength"), "filed_as": j.get("filed"),
         "mood": bool(eff.get("feel")), "question": bool(eff.get("wonder")),
         "attention": bool(att), "met": bool(att.get("met")), "touched": att.get("touched")}
    sub.append({"id": r["id"], "ts": r["ts"], "text": j.get("thought"), "grounds": gr, "fate": f})
outputs["subconscious"] = sub

# ------------------------------------------------- loom, reverie, preoccupation
for fac in ("loom", "reverie", "preoccupation"):
    rows = []
    for r in ev("reflective_pass", source=fac):
        j = r["j"]
        k = j.get("armed")
        if not k:
            continue
        text = j.get("realization") or j.get("text") or ""
        q = ST.get(k, {}).get("j", {}).get("question", "")
        gr = [beat(b) for b in j.get("beat_ids") or []]
        rows.append({"id": r["id"], "ts": r["ts"], "key": k, "text": text, "to_him": q,
                     "grounds": gr, "fate": curiosity_fate(k)})
    outputs[fac] = rows

# ------------------------------------------------------- curiosity (all minted)
cur = []
seen_keys = set()
for r in ev("note_curiosity"):
    j = r["j"]
    k = j.get("key")
    if k in seen_keys:
        continue
    seen_keys.add(k)
    s = ST.get(k, {}).get("j", {})
    gr = [beat(b) for b in s.get("beat_ids") or []]
    origin = j.get("origin") or ("mull-tool" if j.get("session_id") == "reachy-iv" else
                                 "voice-tool" if j.get("session_id") == "reachy" else "?")
    cur.append({"id": r["id"], "ts": r["ts"], "key": k, "origin": origin,
                "text": j.get("question"), "grounds": gr, "fate": curiosity_fate(k)})
outputs["curiosity"] = cur

# ------------------------------------------------------------ research findings
res = []
told_goals = {r["j"].get("goal") for r in ev("goals.told")}
for r in ev("curiosity.finding"):
    j = r["j"]
    st = finding_standing(j.get("source_url"))
    res.append({"id": r["id"], "ts": r["ts"], "key": j.get("key"), "text": j.get("finding"),
                "grounds": [(str(j.get("source_url"))[:120], st, None)],
                "fate": curiosity_fate(j.get("key"))})
outputs["research"] = res

# ----------------------------------------------------------------- predict, belief
pred = []
scored = {r["j"]["id"]: r["j"] for r in ev("predict_scored")}
for r in ev("predict_forecast"):
    j = r["j"]
    s = scored.get(j["id"])
    pred.append({"id": r["id"], "ts": r["ts"], "text": json.dumps(j.get("p")),
                 "grounds": [(j.get("cell"), "thought", None)],
                 "fate": {"scored": bool(s), "occurred": s and s["occurred"],
                          "beat_null": s and s.get("llm", 9) < s.get("null", 0)}})
outputs["predict"] = pred
bel = [{"id": r["id"], "ts": r["ts"], "text": r["j"].get("words"), "grounds": [], "fate": {"event": r["e"]}}
       for r in ev("belief.held") + ev("belief.broken")]
outputs["belief"] = sorted(bel, key=lambda x: x["id"])
outputs["replay"] = []

# -------------------------------------------------------------------- defects
num = {"window": [WIN0, WIN1], "faculties": {}}
for fac, rows in outputs.items():
    n = len(rows)
    d = {"outputs": n}
    if n:
        d["only_heard_or_thought"] = sum(only_heard_thought(x["grounds"]) for x in rows)
        d["machinery_or_own_failure"] = sum(machinery(x["text"]) or machinery(x.get("to_him", ""))
                                            for x in rows)
        d["stale_2d"] = sum(stale(x["ts"], x["grounds"]) for x in rows)
        d["standing_of_grounds"] = dict(C(g[1] for x in rows for g in x["grounds"]))
        if "fate" in rows[0] and fac in ("loom", "reverie", "preoccupation", "curiosity", "research"):
            d["fate"] = dict(C(fate_bucket(x["fate"]) for x in rows))
            d["opportunities_total"] = sum(x["fate"]["opportunities"] for x in rows)
            d["filed_on_a_page"] = sum(bool(x["fate"]["filed"]) for x in rows)
            d["filed_on_ryan"] = sum("ryan" in x["fate"]["filed"] for x in rows)
            d["not_his"] = sum(x["fate"]["not_his"] for x in rows)
        if fac == "mull":
            d["fate"] = {k: sum(bool(x["fate"][k]) for x in rows)
                         for k in ("mood", "question", "advanced", "agenda", "interest", "filed")}
            d["fate"]["no_effect_row"] = sum(not x["fate"]["effects_recorded"] for x in rows)
            d["left"] = dict(C(x["fate"]["left"] for x in rows))
        if fac == "subconscious":
            d["fate"] = {"mood": sum(x["fate"]["mood"] for x in rows),
                         "question": sum(x["fate"]["question"] for x in rows),
                         "attention": sum(x["fate"]["attention"] for x in rows),
                         "met_a_want": sum(x["fate"]["met"] for x in rows),
                         "filed_duplicate": sum(x["fate"]["filed_as"] == "duplicate" for x in rows)}
            d["kind"] = dict(C(x["fate"]["kind"] for x in rows))
        if fac == "curiosity":
            d["by_origin"] = dict(C(x["origin"] for x in rows))
            d["fate_by_origin"] = {o: dict(C(fate_bucket(x["fate"]) for x in rows if x["origin"] == o))
                                   for o in d["by_origin"]}
        if fac == "predict":
            d["scored"] = sum(x["fate"]["scored"] for x in rows)
            d["occurred"] = dict(C(o for x in rows if x["fate"]["occurred"] for o in x["fate"]["occurred"]))
    num["faculties"][fac] = d

# chains (robot-initiated lines): by faculty and reply
num["spoken_lines"] = {
    "by_faculty_outcome": {f"{c['faculty']}|{c['outcome']}": n
                           for (c_f, c_o), n in C((c["faculty"], c["outcome"]) for c in CH).items()
                           for c in [{"faculty": c_f, "outcome": c_o}]},
    "by_faculty_reply": {f"{f}|{r}": n for (f, r), n in
                         C((c["faculty"], c["reply"]) for c in CH if c["outcome"] == "spoken").items()},
    "autoflag_taken_up_vs_read": {f"{a}|{b}": n for (a, b), n in
                                  C((bool(c["taken_up"]), c["reply"]) for c in CH
                                    if c["outcome"] == "spoken").items()},
}


# -------------------------------------------------------------------- samples
def sample(rows, n=12):
    if not rows:
        return []
    k = max(1, len(rows) // n)
    return rows[::k][:n]


with open(f"{OUT}/samples.md", "w") as fh:
    fh.write("# 737 fixed samples: every k-th output of the week, k = floor(N/12)\n\n")
    for fac, rows in outputs.items():
        sm = sample(rows)
        k = max(1, len(rows) // 12) if rows else 0
        fh.write(f"## {fac}: N={len(rows)}, k={k}\n\n")
        for x in sm:
            g = "; ".join(f"{a} [{b}{' ' + c[:16] if c else ''}]" for a, b, c in x["grounds"][:8])
            fh.write(f"- **{x['id']}** {x['ts'][:19]}Z: {json.dumps(x['text'])}\n")
            if x.get("to_him"):
                fh.write(f"  - to him: {json.dumps(x['to_him'])}\n")
            fh.write(f"  - grounds: {g or 'none recorded'}\n")
            fh.write(f"  - fate: {json.dumps(x['fate'])}\n")
            fh.write(f"  - code flags: machinery={machinery(x['text']) or machinery(x.get('to_him',''))}, "
                     f"only_heard_or_thought={only_heard_thought(x['grounds'])}, "
                     f"stale_2d={stale(x['ts'], x['grounds'])}\n")
        fh.write("\n")
        num["faculties"][fac]["sample_ids"] = [x["id"] for x in sm]

import os  # noqa: E402
os.makedirs(f"{OUT}/outputs", exist_ok=True)
for fac, rows in outputs.items():
    with open(f"{OUT}/outputs/{fac}.jsonl", "w") as fh:
        for x in rows:
            fh.write(json.dumps(x) + "\n")
json.dump(num, open(f"{OUT}/numbers.json", "w"), indent=1)
print(json.dumps(num, indent=1)[:6000])
