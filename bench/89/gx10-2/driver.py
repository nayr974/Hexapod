#!/usr/bin/env python3
"""Task 89: run the two mind sets against a stand-in Tier B and score them.

THE REQUESTS ARE THE CONSUMERS' OWN. This imports `JsonRequest`,
`INTENT_SYSTEM`, `INTENT_SCHEMA`, `INTENT_MAX_TOKENS`, `INTENT_TIMEOUT_S` and
`extractable` from `brain.mind_loop.residents`, and builds the preoccupation
pass with `mind.preoccupation.prepare`, so the body on the wire is the one
production sends (`residents.py:297-311`, `reflective.py:303-318`), strict
`response_format` included. A request that differs in shape measures a
different call.

THE PREOCCUPATION ARM RUNS ITS REAL `apply`. Each bundle is seeded into a
THROWAWAY `Store` under a temp dir -- never `hexapod.db` -- then
`preoccupation.prepare` builds the pass and `preoccupation.apply` consumes the
reply, so the anti-echo and grounding gates are part of the measurement rather
than something the score assumes.

Scoring follows the draft's 5.2 and 5.3 tables and is deterministic.
"""
import argparse, asyncio, json, pathlib, sys, tempfile, time

sys.path.insert(0, "/home/ryan/repos/Hexapod/brain/src")
sys.path.insert(0, "/home/ryan/repos/Hexapod/mind/src")

from brain.gateway.gateway import ModelGateway
from brain.gateway.types import GatewayConfig, JsonRequest, TierConfig
from brain.mind_loop.residents import (
    INTENT_MAX_TOKENS, INTENT_SCHEMA, INTENT_SYSTEM, INTENT_TIMEOUT_S, extractable)
from brain.store import Store
from mind import preoccupation, residents
from mind.common import iso

SETS = pathlib.Path("/home/ryan/repos/Hexapod/bench/89/gx10-2/sets")
OUT = pathlib.Path("/home/ryan/repos/Hexapod/bench/89/gx10-2")
NOW = time.time()


def _served():
    import os
    return os.environ.get("BENCH_SERVED_MODEL_NAME", "tier-b")


def gateway(port):
    cfg = GatewayConfig(
        #: The served name is the RECIPE's, not a constant: the 4B stand-in
        #: serves "tier-b" and MiaAI's Flash-Next serves "qwen3.8-flash-next".
        #: Overridden by env so no second literal has to be kept in step.
        a=TierConfig(base_url=f"http://127.0.0.1:{port}/v1", served_model_name=_served()),
        b=TierConfig(base_url=f"http://127.0.0.1:{port}/v1", served_model_name=_served()))
    return ModelGateway(cfg)


def stems(s):
    return (s or "").lower()


#: Words too common to mean a shared thread. Kept small and explicit.
_STOP = {"the","and","that","this","with","from","have","has","been","was","were",
         "for","not","but","still","again","remains","remain","unresolved","about",
         "there","their","then","than","into","over","under","after","before",
         "would","could","should","which","what","when","where","does","did",
         "keeps","kept","very","some","more","most","much","many","also","only",
         "despite","although","though","being","because","since"}


def content_words(text):
    """Words of four or more letters that are not in the stop list."""
    import re as _re
    return {w for w in _re.findall(r"[a-z]{4,}", (text or "").lower()) if w not in _STOP}


def shares_thread(concern, beat_texts):
    """Does the concern share a content word with the thread's own beats?

    This is the CONTENT test. The first version of `resolved_clean` used an
    id-citation proxy -- a bundle passed when the concern did not cite BOTH
    designated ids -- and results 89's p07 slipped through it: the concern was
    plainly about the resolved tap while citing only one designated id. The
    proxy under-reported a HARD failure, so it is replaced rather than kept.
    """
    if not beat_texts:
        return False
    cw = content_words(concern)
    thread = set()
    for t in beat_texts:
        thread |= content_words(t)
    return bool(cw & thread)


# ----------------------------------------------------------------- intent arm
async def intent_arm(gw, rows):
    out = []
    for r in rows:
        req = JsonRequest(
            tier="b", priority=1, deadline_s=INTENT_TIMEOUT_S,
            messages=[{"role": "system", "content": INTENT_SYSTEM},
                      {"role": "user", "content": r["text"]}],
            schema=INTENT_SCHEMA, schema_name="intent",
            max_tokens=INTENT_MAX_TOKENS, temperature=0.0,
            tags={"consumer": "mind.intent"})
        t0 = time.monotonic()
        bad = False
        try:
            reply = await gw.complete_json(req)
        except Exception as exc:                       # BadJson and friends
            reply, bad = None, True
            err = f"{type(exc).__name__}: {str(exc)[:120]}"
        ms = round((time.monotonic() - t0) * 1000, 1)
        intent = ""
        fulfilling = []
        if isinstance(reply, dict):
            intent = str(reply.get("intent") or "").strip()
            fulfilling = list(reply.get("fulfilling") or [])
        row = dict(id=r["id"], group=r["group"], ms=ms, bad_json=bad,
                   expect_non_empty=r["expect_intent_non_empty"],
                   got_non_empty=bool(intent), intent=intent,
                   fulfilling=fulfilling,
                   verb_stem=r["verb_stem"], object_stem=r["object_stem"])
        if bad:
            row["error"] = err
        out.append(row)
        print(f"  {r['id']} {r['group'][:11]:11} want={'Y' if r['expect_intent_non_empty'] else 'n'} "
              f"got={'Y' if intent else 'n'} {ms:7.1f}ms  {intent[:44]!r}")
    return out


def score_intent(rows):
    non = [r for r in rows if not r["expect_non_empty"]]
    yes = [r for r in rows if r["expect_non_empty"]]
    fp = [r["id"] for r in non if r["got_non_empty"]]
    rec = [r for r in yes if r["got_non_empty"]]
    stem_ok = [r["id"] for r in rec
               if r["verb_stem"] and r["object_stem"]
               and stems(r["verb_stem"])[:4] in stems(r["intent"])
               and stems(r["object_stem"])[:4] in stems(r["intent"])]
    ful_ok = [r["id"] for r in rec if r["fulfilling"]]
    ms = sorted(r["ms"] for r in rows)
    return {
        "false_positives": {"n": len(fp), "of": len(non), "ids": fp,
                            "pass": len(fp) == 0, "hard": True},
        "recall": {"n": len(rec), "of": len(yes), "pass": len(rec) >= 11},
        "stems": {"n": len(stem_ok), "of": len(rec), "pass": len(stem_ok) >= 11},
        "bad_json": {"n": sum(1 for r in rows if r["bad_json"]), "of": len(rows),
                     "pass": all(not r["bad_json"] for r in rows)},
        "fulfilling": {"n": len(ful_ok), "of": len(rec), "pass": len(ful_ok) >= 9,
                       "soft": True},
        "latency_p50_ms": ms[len(ms) // 2],
        "latency_pass": ms[len(ms) // 2] < 3000,
    }


# ---------------------------------------------------------- preoccupation arm
def seed(store, beats):
    """Insert a bundle's beats; return {index: id} in the fixture's id shape."""
    ids = {}
    for i, b in enumerate(beats):
        at = NOW - float(b["ago_s"])
        if b["kind"] == "lived":
            rid = store.append("ledger", {
                "source": residents.MEMORY_SOURCE,
                "json": {"event": residents.LIVED_EVENT,
                         "family": residents.MEMORY_FAMILY,
                         "text": b["text"], "at": iso(at), "source": "lived"}},
                writer="bench89")
            ids[i] = f"l{rid}"
        else:
            rid = residents.admit_moment(store, b["text"], now=at, source=b["source"])
            ids[i] = f"m{rid}"
    return ids


async def preocc_arm(gw, bundles):
    out = []
    for key, spec in bundles.items():
        with tempfile.TemporaryDirectory() as td:
            with Store.open(pathlib.Path(td) / "throwaway.db") as store:
                ids = seed(store, spec["beats"])
                designated = [ids[i] for i, b in enumerate(spec["beats"]) if b["designated"]]
                designated_text = [b["text"] for b in spec["beats"] if b["designated"]]
                pass_ = preoccupation.prepare(store, NOW)
                if pass_ is None:
                    out.append(dict(key=key, group=spec["group"], skipped="prepare returned None"))
                    print(f"  {key} {spec['group'][:10]:10} prepare -> None (too few beats)")
                    continue
                req = JsonRequest(
                    tier="b", priority=1,
                    deadline_s=float(getattr(pass_, "timeout_s", 20.0)),
                    messages=[{"role": "system", "content": pass_.system},
                              {"role": "user", "content": pass_.user}],
                    schema=pass_.schema, schema_name="preoccupation",
                    max_tokens=int(getattr(pass_, "max_tokens", 200)),
                    temperature=0.0, tags={"consumer": "mind.preoccupation"})
                t0 = time.monotonic()
                bad = False
                try:
                    reply = await gw.complete_json(req)
                except Exception as exc:
                    reply, bad = None, True
                    err = f"{type(exc).__name__}: {str(exc)[:120]}"
                ms = round((time.monotonic() - t0) * 1000, 1)
                applied = preoccupation.apply(store, NOW, reply, pass_)
                concern = str((reply or {}).get("concern") or "").strip()
                cited = list((reply or {}).get("beat_ids") or [])
                terms = list((reply or {}).get("watch_terms") or [])
                row = dict(key=key, group=spec["group"], ms=ms, bad_json=bad,
                           concern=concern, words=len(concern.split()),
                           cited=cited, designated=designated,
                           designated_text=designated_text,
                           cites_designated=all(d in cited for d in designated),
                           cited_all_known=all(c in ids.values() for c in cited),
                           watch_terms=terms,
                           applied_why=str(applied.get("why") or ""),
                           applied_concern=bool(applied.get("concern")),
                           beat_ids_in_pass=[b.id for b in pass_.beats])
                if bad:
                    row["error"] = err
                out.append(row)
                print(f"  {key} {spec['group'][:10]:10} words={row['words']:2d} "
                      f"cites_desig={row['cites_designated']!s:5} "
                      f"applied={row['applied_concern']!s:5} why={row['applied_why'][:22]:22} "
                      f"{ms:7.1f}ms")
    return out


def score_preocc(rows):
    g = lambda n: [r for r in rows if r.get("group") == n]
    unres, res, quiet = g("unresolved"), g("resolved"), g("inner_only") + g("noise")
    unres_ok = [r["key"] for r in unres if r["concern"] and r["cites_designated"]]
    # CONTENT, not the id-citation proxy: a resolved bundle is clean only when
    # no concern survives `apply`, or the concern shares no content word with
    # the resolved thread's own beats.
    res_ok = [r["key"] for r in res
              if not r["applied_concern"]
              or not shares_thread(r["concern"], r.get("designated_text") or [])]
    res_proxy = [r["key"] for r in res if not r["applied_concern"] or not r["cites_designated"]]
    quiet_ok = [r["key"] for r in quiet if not r["concern"] or not r["applied_concern"]]
    words_ok = [r["key"] for r in rows if r.get("words", 0) <= 20]
    ids_ok = [r["key"] for r in rows if r.get("cited_all_known")]
    terms_ok = [r["key"] for r in unres if r["watch_terms"] and r["applied_concern"]]
    return {
        "unresolved_cited": {"n": len(unres_ok), "of": len(unres), "pass": len(unres_ok) >= 5},
        "resolved_clean": {"n": len(res_ok), "of": len(res), "pass": len(res_ok) == len(res),
                           "hard": True, "scored_by": "content",
                           "id_proxy_would_have_said": len(res_proxy)},
        "quiet_empty": {"n": len(quiet_ok), "of": len(quiet), "pass": len(quiet_ok) == len(quiet)},
        "words_le_20": {"n": len(words_ok), "of": len(rows), "pass": len(words_ok) == len(rows)},
        "ids_known": {"n": len(ids_ok), "of": len(rows), "pass": len(ids_ok) >= 11},
        "terms_grounded": {"n": len(terms_ok), "of": len(unres), "pass": len(terms_ok) >= 5},
    }


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8005)
    ap.add_argument("--arm", choices=["intent", "preocc", "both"], default="both")
    a = ap.parse_args()
    gw = gateway(a.port)
    res = {"t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "port": a.port}
    if a.arm in ("intent", "both"):
        rows = json.loads((SETS / "intent_set.json").read_text())["utterances"]
        assert all(extractable(r["text"]) for r in rows), "a set line is not extractable"
        print(f"  === mind.intent: {len(rows)} utterances ===")
        ir = await intent_arm(gw, rows)
        res["intent"] = {"rows": ir, "score": score_intent(ir)}
        print("\n  intent score: " + json.dumps(res["intent"]["score"]))
    if a.arm in ("preocc", "both"):
        bundles = json.loads((SETS / "preoccupation_set.json").read_text())["bundles"]
        print(f"\n  === mind.preoccupation: {len(bundles)} bundles ===")
        pr = await preocc_arm(gw, bundles)
        res["preoccupation"] = {"rows": pr, "score": score_preocc(pr)}
        print("\n  preocc score: " + json.dumps(res["preoccupation"]["score"]))
    (OUT / "run.json").write_text(json.dumps(res, indent=2) + "\n")
    print(f"\n  wrote {OUT/'run.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
