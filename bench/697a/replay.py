"""BRIEF 697 A: 664's own sort on the names minted over a replay of three of
his days, old naming and new. Uncollected (bench/). Reads 664's items.tsv
(the names as they were minted, with 664's bins) and pull697.json.gz (gx10-1,
read-only: every curiosity.* row, mind.page.*, mind.goals, goals.lookup rows),
and re-names each item through THIS tree's code:

  inner life IDEA   inner_life.idea_parts(topic, question)  (the row keeps
                    the subject as `topic` and the old name as `question`)
  goals finding     goals.finding_name: the replayed passes wrote no FOUND
                    line, so each is its goal's subject plus "what I found"
  page cards        page_cards.display_name(page); the gap's words are the
                    writer's, replayed by writer.py (a model call) when run
  one record twice  agenda's one entry per record: the second item of a
                    record offered at once as `topic` and `curiosity` is not
                    shown to the decider, so it names nothing

Usage: replay.py ITEMS.tsv PULL.json.gz [WRITER.jsonl] > OUT.json
"""
import csv
import datetime as dt
import gzip
import json
import re
import sys
import zoneinfo

from brain.mind_loop import inner_life as il

from mind import agenda, goals, page_cards

TZ = zoneinfo.ZoneInfo("America/Vancouver")
DAYS = ("2026-11-25", "2026-11-26", "2026-11-27")


def robot_day(iso: str) -> str:
    t = dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(TZ)
    return (t - dt.timedelta(hours=4)).date().isoformat()


def main() -> None:
    items = list(csv.DictReader(open(sys.argv[1]), delimiter="\t"))
    pull = json.load(gzip.open(sys.argv[2]))
    writer = {}
    if len(sys.argv) > 3:
        for line in open(sys.argv[3]):
            r = json.loads(line)
            writer[r["old_question"]] = r["new_gap"]
    cur = pull["curiosity"]
    lookups = {(r["j"]["goal"], r["j"]["n"]): r["j"] for r in pull["lookup"] if "n" in r["j"]}
    g = pull["single"]["mind.goals"]["json"]
    titles = {}
    for goal in [*(g.get("goals") or []), *(g.get("archived") or [])]:
        titles[goal["id"]] = str(goal.get("title") or "")
    pages_by_name = {}
    for v in pull["pages"].values():
        pages_by_name[str(v["json"].get("name"))] = v["json"]

    def finding_for(r):
        rec, sub = r["record"], r["stored_subject"]
        if rec.startswith(goals.FINDING_KEY_PREFIX):
            gid, _, n = rec[len(goals.FINDING_KEY_PREFIX):].rpartition("#")
            key = (gid, int(n))
        else:
            m = re.match(r"found (\d+) (.*)$", sub)
            if not m:
                return None
            n, stem = int(m.group(1)), m.group(2).strip()
            hits = [k for k in lookups if k[1] == n and agenda.slug(k[0]).startswith(
                agenda.slug(stem)[:30])]
            if len(hits) != 1:
                return None
            key = hits[0]
        #: The replayed passes were never asked for a FOUND line (it is new),
        #: so each finding takes the boundary's fallback: its goal's subject
        #: plus "what I found" (`goals.finding_name`), as the new code would.
        title = titles.get(key[0]) or r["name"].replace("finding of goal: ", "")
        return goals.finding_name({}, {"title": title})

    # (5): a record offered at once as `topic` and `curiosity`: the second
    # born while the first is live is not shown to the decider.
    by_record = {}
    for r in items:
        if r["origin"] in agenda.RECORD_ORIGINS and r["record"].startswith("curiosity."):
            by_record.setdefault(r["record"], []).append(r)
    hidden = set()
    for rows in by_record.values():
        rows.sort(key=lambda r: r["born_utc"])
        for a in rows:
            for b in rows:
                if b is a or b["origin"] == a["origin"] or b["born_utc"] < a["born_utc"]:
                    continue
                if b["ref"] in hidden or a["ref"] in hidden:
                    continue
                if not a["end_utc"] or a["end_utc"] > b["born_utc"]:
                    # the asked item wants more (9 against a topic's <= 7)
                    loser = a if a["origin"] == "topic" else b
                    hidden.add(loser["ref"])

    out = []
    for r in items:
        old = r["name"]
        new, how = old, "unchanged"
        fac = r["minting_faculty"]
        if fac == "inner_life IDEA":
            row = (cur.get(r["record"]) or {}).get("json") or {}
            subject = str(row.get("topic") or old.partition("|")[0]).strip()
            new = il.idea_parts(subject, str(row.get("question") or old))[0]
            how = "idea_parts"
        elif fac == "goals" and r["kind"] == "finding":
            name = finding_for(r)
            if name:
                new, how = name, "finding_name"
            else:
                how = "finding unresolved (kept)"
        elif fac == "page cards":
            row = (cur.get(r["record"]) or {}).get("json") or {}
            q = str(row.get("question") or old)
            m = re.match(r"^(To ask him about|About) (.*?): (.*)$", q)
            if m and m.group(2) in pages_by_name:
                page = pages_by_name[m.group(2)]
                gap = writer.get(q, m.group(3))
                new = page_cards.question_for(page, gap,
                                              to_him=m.group(1).startswith("To ask"))
                how = "display_name + writer" if q in writer else "display_name"
                if q in writer and not gap:
                    new, how = None, "the new writer wrote no such gap: nothing armed"
        if r["ref"] in hidden:
            new, how = None, "one entry per record: not shown"
        out.append({"ref": r["ref"], "born": r["born_utc"], "minted": r["minted_utc"],
                    "end": r["end_utc"], "day": robot_day(r["minted_utc"]),
                    "faculty": fac, "origin": r["origin"], "kind": r["kind"],
                    "record": r["record"], "old": old, "old_bin": r["bin"],
                    "dup_of_664": r["near_duplicate_of"],
                    "new": new, "how": how})
    json.dump({"days": DAYS, "items": out}, sys.stdout, indent=1)


if __name__ == "__main__":
    main()
