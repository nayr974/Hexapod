#!/usr/bin/env python3
"""Task 96 B.1: what churns in the prompt tail between two consecutive turns.

Offline. No store, no model call, no live state: two fixture states one turn
apart -- the same room, one minute later, one new recall line -- rendered
through the real block renderers, tokenised with the model's own tokenizer, and
diffed line by line.

THE POINT IS THE DENOMINATOR. Results 70's A.3b is "worth about 230 ms on a
median turn", and states plainly that 230 ms is the WHOLE tail, so A.3b's real
figure is some fraction of it. This measures that fraction before anything is
changed, so each step in B.2 can be weighed against its own saving and the
brief's rule -- a step saving under 20 tokens is not taken -- can be applied to
a number rather than a hope.

Tokenizer: Qwen/Qwen3.5-4B's own, from the local snapshot, offline. `approx_tokens`
(the assembler's own estimator) is reported beside it so the two can be compared.
"""
import argparse, difflib, glob, json, os, pathlib, sys

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
sys.path.insert(0, "/home/ryan/repos/Hexapod/brain/src")
sys.path.insert(0, "/home/ryan/repos/Hexapod/mind/src")

from brain.context.blocks import approx_tokens, render_now, render_room, render_self

OUT = pathlib.Path("/home/ryan/repos/Hexapod/bench/96/gx10-2")
#: 2026-09-24 07:20:00 and 07:21:00 local -- one turn apart, as the brief says.
T0 = 1790234400.0
T1 = T0 + 60.0
TZ = "America/Vancouver"


def tokenizer():
    from transformers import AutoTokenizer
    p = glob.glob("/home/ryan/.cache/huggingface/hub/"
                  "models--Qwen--Qwen3.5-4B/snapshots/*")[0]
    return AutoTokenizer.from_pretrained(p)


#: THE OBSERVATION IS FIXED AND ONLY `now` MOVES. A first version of this
#: fixture advanced the room's `at` with the clock, so both renders said "12 s
#: ago" and the room showed ZERO churn -- which is the opposite of A.3b's whole
#: premise. In a real pair of turns it is the SAME observation seen a minute
#: later, so `ago()` renders 12 s and then 72 s. Modelling that wrongly would
#: have measured the churn away.
def _iso(ts, back=0.0):
    import datetime as _dt
    return (_dt.datetime.fromtimestamp(ts - back, _dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


ROOM_SEEN_AT = T0 - 12.0
GIST_AT = T0 - 40.0
ENTITY_AT = (T0 - 95.0, T0 - 260.0, T0 - 640.0)
GIST_TEXT = ("A man sits at a workbench under a hanging lamp, a soldering iron "
             "in a stand beside an open tin of parts, with a bicycle wheel "
             "propped against the shelves behind him.")


def room_state(now):
    """The live row's shape, from tests/rules/test_context.py:737. A first
    version of this fixture invented its own keys and rendered the BLIND path
    ("the camera is not ok"), so `ago()` never ran and the room showed zero
    churn -- a second way the same measurement could have been silently
    measured away."""
    del now
    return {"ts": _iso(ROOM_SEEN_AT), "camera_ok": True,
            "people": 1, "unknowns": 0,
            "last_present_ts": _iso(ROOM_SEEN_AT), "names": ["Ryan"],
            "gist": GIST_TEXT}


def entities(now):
    del now
    names = ("kettle", "toolbox", "notebook")
    return [{"name": n, "last_seen": _iso(t), "kind": "object"}
            for n, t in zip(names, ENTITY_AT)]


def self_state():
    """The shape tests/rules/test_context.py:1177 uses, with every stamp FIXED
    so any churn in `## Self` comes from the renderer's relative phrasing and
    not from the fixture moving underneath it."""
    return {
        "mind.mood": {"ts": T0, "mood_line": "Settled, a little curious.",
                      "stance": {"line": "listening"}},
        "mind.need_lane": {"ts": T0, "bands": {"connection": "high"}},
        "mind.soma": {"updated": T0 - 60,
                      "vitals": {"disk": {"line": "The disk is filling up."}}},
        "rest": {"w": 0.32, "resting": False, "depth": 0.6, "ts": _iso(T0, 30)},
        "mind.taste": {"line": "Still on the Reich record.",
                       "concept_line": "How a room sounds when it is empty."},
        "mind.route_intents_durable": {"intents": [
            {"ts": T0 - 600, "speaker": "Ryan", "intent": "ask about the delivery",
             "when_hint": "tomorrow", "status": "open"}]},
    }


def recall_lines(extra):
    """Recall renders one line per hit: `<minute stamp> · <label> · <snippet>`
    (`recall.py:769-780`). The stamps are what churn; the text does not."""
    base = [
        ("2026-09-23 18:04", "ryan", "the kettle keeps tripping the breaker"),
        ("2026-09-23 17:51", "ryan", "the bench light needs a new starter"),
        ("2026-09-22 20:12", "ryan", "the notebook lives on the third shelf"),
        ("2026-09-22 11:38", "ryan", "the back gate sticks in the damp"),
    ]
    if extra:
        base.insert(0, ("2026-09-24 07:20", "ryan", "the ferns want watering today"))
    return "\n".join(f"{ts} · {who} · {txt}" for ts, who, txt in base)


def blocks_at(now, *, extra_recall):
    return {
        "now": render_now(now, TZ),
        "room": render_room(room_state(now), entities(now), now=now),
        "self": render_self(self_state(), now=now, tz=TZ),
        "recall": recall_lines(extra_recall),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    tok = tokenizer()
    n = lambda s: len(tok.encode(s)) if s else 0

    a_blocks = blocks_at(T0, extra_recall=False)
    b_blocks = blocks_at(T1, extra_recall=True)

    print(f"  {'block':<12} {'tok A':>6} {'tok B':>6} {'approx':>7} "
          f"{'lines':>6} {'churned':>8}  which")
    report = {}
    total_a = total_b = churn_tok = 0
    for name in ("now", "room", "self", "recall"):
        ta, tb = a_blocks[name], b_blocks[name]
        la, lb = ta.splitlines(), tb.splitlines()
        diff = [l for l in difflib.unified_diff(la, lb, lineterm="", n=0)
                if l.startswith(("+", "-")) and not l.startswith(("+++", "---"))]
        changed = sorted({l[1:].strip()[:38] for l in diff})
        # tokens carried by the lines that differ, on the NEW render
        ch_tok = sum(n(l[1:]) for l in diff if l.startswith("+"))
        total_a += n(ta); total_b += n(tb); churn_tok += ch_tok
        report[name] = {"tokens_a": n(ta), "tokens_b": n(tb),
                        "approx_b": approx_tokens(tb),
                        "lines": len(lb), "churned_lines": len(changed),
                        "churn_tokens": ch_tok, "changed": changed}
        print(f"  {name:<12} {n(ta):6d} {n(tb):6d} {approx_tokens(tb):7d} "
              f"{len(lb):6d} {len(changed):8d}  "
              f"{'; '.join(changed)[:52] if changed else '-'}")
    print(f"  {'TOTAL':<12} {total_a:6d} {total_b:6d}")
    # ---- what actually costs: displacement, not churn --------------------
    # The prefix cache is valid up to the FIRST byte that differs, so a block
    # that churns costs its own tokens PLUS everything after it. Per-block
    # churn is not the saving; the order is.
    ORDER_TODAY = ("now", "room", "self", "recall")
    ORDER_PROPOSED = ("self", "room", "recall", "now")   # `## Now` last, Self first

    def displaced(order):
        toks = [report[n]["tokens_b"] for n in order]
        churns = [report[n]["churned_lines"] > 0 for n in order]
        first = next((i for i, c in enumerate(churns) if c), None)
        return 0 if first is None else sum(toks[first:])

    def displaced_if_room_stable(order):
        toks = [report[n]["tokens_b"] for n in order]
        churns = [report[n]["churned_lines"] > 0 and n != "room" for n in order]
        first = next((i for i, c in enumerate(churns) if c), None)
        return 0 if first is None else sum(toks[first:])

    d_today = displaced(ORDER_TODAY)
    d_moved = displaced(ORDER_PROPOSED)
    d_both = displaced_if_room_stable(ORDER_PROPOSED)
    print(f"\n  DISPLACEMENT -- the cache is valid to the first differing byte,")
    print(f"  so a churning block costs its own tokens AND every one after it.")
    print(f"    today's order   {' -> '.join(ORDER_TODAY):<34} {d_today:4d} tokens displaced")
    print(f"    `## Now` last   {' -> '.join(ORDER_PROPOSED):<34} {d_moved:4d}")
    print(f"    + room bucketed {'(ago() stable)':<34} {d_both:4d}")
    print(f"    saving from the move alone      {d_today - d_moved:4d} tokens")
    print(f"    saving from the move + bucket   {d_today - d_both:4d} tokens")
    report["_displacement"] = {
        "order_today": list(ORDER_TODAY), "displaced_today": d_today,
        "order_proposed": list(ORDER_PROPOSED), "displaced_moved": d_moved,
        "displaced_moved_and_bucketed": d_both,
        "saving_move": d_today - d_moved,
        "saving_move_and_bucket": d_today - d_both,
    }

    print(f"\n  tail tokens that CHANGED between the two turns: {churn_tok}")
    print(f"  of a tail of {total_b} tokens "
          f"({churn_tok / total_b * 100:.1f} %)")
    print("\n  Every changed token displaces the cached prefix from that point")
    print("  on, so this is the churn B.2's knobs can address. Results 70's")
    print("  230 ms is the WHOLE tail; this is the share of it that is ours.")
    (OUT / "B1-churn.json").write_text(json.dumps(
        {"t0": T0, "t1": T1, "tz": TZ, "tail_tokens_a": total_a,
         "tail_tokens_b": total_b, "churn_tokens": churn_tok,
         "blocks": report}, indent=2) + "\n")
    print(f"\n  wrote {OUT/'B1-churn.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
