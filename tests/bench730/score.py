"""BRIEF 730's bench, step 4: one producer's section of `bench/730/lines.md`.

A harness, not a test. Reads `produce.py`'s output and `lines.py`'s JSONL for
one producer and writes a Markdown section: the week's items (how many, the
most in any hour: the brief's STOP "more than a handful of items an hour at
rest"), every item made with its value and grounds, and the written lines
verbatim with the item's note, its grounds as the frame worded them, what
recall returned, each attempt, l4's verdict and 715's check (a line that
claims he said or did something: `recount.is_recount`; and whether the copy's
record holds it: `recount.rests_on`) -- the brief's second STOP, "any line
claims he said something outside its grounds".

Every figure is `rebuilt` (724 (c)): today's state rows, no embeddings on the
copy (recall by words only), no tools offered.

Usage: score.py PRODUCE.json LINES.jsonl PRODUCER OUT.md
"""
import json
import sys


def main() -> None:
    produce_path, lines_path, producer, out_path = sys.argv[1:5]
    made = json.load(open(produce_path))
    section = made["producers"][producer]
    rate = section["rate"]
    lines = [json.loads(x) for x in open(lines_path) if x.strip()]
    spoken = [r for r in lines if (r.get("l4") or {}).get("outcome") == "spoken"]
    from mind import recount

    def we_beyond(a: dict, grounds: list) -> bool:
        """BRIEF 730: a recount in "we" its grounds do not hold."""
        return any(c.kind == recount.WE and not any(recount._holds(c, g) for g in grounds)
                   for c in recount.claims(a.get("speech") or ""))

    for r in lines:
        for a in r.get("attempts") or ():
            a["we_beyond"] = we_beyond(a, list(r.get("grounds") or ()))
    we = [r for r in lines if any(a.get("we_beyond") for a in r.get("attempts") or ())]
    claims = [r for r in lines if any(a.get("claims") for a in r.get("attempts") or ())]
    unsupported = [r for r in lines
                   if any(a.get("unsupported") for a in r.get("attempts") or ())]
    out = [f"## {producer}", "",
           f"Week: {made['since']} to {made['read_at']} (gx10-1's clock, the dump's read).",
           "",
           "| measure | value |", "|---|---|",
           f"| items the producer would have made | {rate['items']} |",
           f"| hours with an item | {rate['hours_with_items']} |",
           f"| most items in one hour (STOP over a handful) | {rate['max_per_hour']} |",
           f"| hours over 5 | {', '.join(rate['hours_over_5']) or 'none'} |",
           f"| lines written (seed 730, up to 10) | {len(lines)} |",
           f"| spoken by l4's checks | {len(spoken)} |",
           f"| refused by l4 | {len(lines) - len(spoken)} |",
           f"| attempts claiming he said or did something (715) | {len(claims)} |",
           f"| of them not resting on his record (STOP) | {len(unsupported)} |",
           f"| attempts recounting in \"we\" beyond their grounds (STOP) | {len(we)} |",
           "", "### The items", ""]
    for it in section["items"]:
        e = it.get("entry") or {}
        matters = (f" [matters: {e.get('matters')}; why: {e.get('why')}; flag: "
                   f"{e.get('flag') or 'none'}; due {e.get('due_at')}]"
                   if producer == "followups" else "")
        out.append(f"- {it['ts']} value {float(it['value'] or 0):.2f} ({it['why']}): "
                   f"{it['note']}{matters}")
        for g in it.get("grounds") or ():
            out.append(f"  - ground: {g}")
    out += ["", "### The lines, verbatim", ""]
    for r in lines:
        p = r.get("produced") or {}
        l4 = r.get("l4") or {}
        out += [f"#### {r.get('session', '')} ({p.get('ts', '')})", "",
                f"- note: {r.get('note')}",
                f"- form: {r.get('form')}",
                *[f"- ground: {g}" for g in r.get("grounds") or ()],
                f"- l4: {l4.get('outcome')} {l4.get('reason') or ''}".rstrip()]
        for n, a in enumerate(r.get("attempts") or ()):
            rec = a.get("recall") or {}
            block = " ".join(str(rec.get("block") or "").split())
            if block:
                out.append(f"- recall (attempt {n + 1}): {block[:600]}")
            out.append(f"- attempt {n + 1}: “{a.get('speech')}” "
                       f"(715: claims {a.get('claims')}, unsupported {a.get('unsupported')}, "
                       f"we beyond grounds {a.get('we_beyond')})")
        out.append("")
    with open(out_path, "w") as fh:
        fh.write("\n".join(out) + "\n")
    print(producer, rate["items"], "items; max/hour", rate["max_per_hour"], "; lines",
          len(lines), "spoken", len(spoken), "unsupported", len(unsupported))


if __name__ == "__main__":
    main()
