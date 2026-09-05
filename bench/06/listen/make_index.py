#!/usr/bin/env python3
"""Regenerate `bench/06/listen/INDEX.md` from `bench/05/text/manifest.tsv`.

A copy of `bench/05/listen/make_index.py` with the paths in its prose pointed
at bench/06. The manifest is still bench/05's, through the `bench/06/text`
symlink, so the forty items and the file names are identical across tasks.

Stdlib only. The item table is generated; everything between the
`<!-- ENGINE NOTES: ... -->` markers is hand-written by the engine agents and
is preserved across a regeneration.

    python3 bench/06/listen/make_index.py
"""

import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MANIFEST = os.path.join(HERE, "..", "text", "manifest.tsv")
INDEX = os.path.join(HERE, "INDEX.md")

BEGIN = "<!-- ENGINE NOTES: begin. Engine agents append below; nothing above is hand-edited. -->"
END = "<!-- ENGINE NOTES: end -->"

HEADER = """# The task 06 listening set

One folder per engine, `bench/06/listen/<engine>/NN-<slug>.wav`, **the same
forty items and the same file names as `bench/05/listen/`**, at the engine's
native rate. Play a task 06 folder against the task 05 folder for the same
engine, item by item. This is what Ryan ranks; the numbers are the second
column (`bench/06/runs/TABLE.md`).

The text is `bench/05/text/manifest.tsv` (reached here as `bench/06/text/`) and the tag vocabulary is documented
in `bench/05/text/README.md` — square-bracket Fish tags, not parentheses. A
tag-aware engine is sent `text_tagged`; an engine with no such control is sent
`text_plain` and its adapter records that.

Rows 01–25 are neutral, 26–40 emotive.

## How to listen

Take one row, play the same `NN-` file in each engine folder back to back, and
write what you hear in that engine's section under **Engine notes** below. The
per-item table is generated — do not hand-edit it; run
`python3 bench/06/listen/make_index.py` to refresh it.

## Items

| id | slug | kind | tags | text (as sent, tags included) |
|---|---|---|---|---|
"""

NOTES_TEMPLATE = """
## Engine notes

One section per engine, appended by that engine's agent when its folder is
complete. Keep the heading shape so the sections read alike.

### `<engine>` — _(pending)_

- **rendered at**: _rate, samples per chunk_
- **tags**: _honoured verbatim / mapped to `<control>` / stripped (no control)_
- **mapping**: _tag → engine control, one line per tag that needed one_
- **rendering notes**: _what the emotive items actually sound like, per item
  where it is worth saying; the ids that came out wrong_
"""


def main():
    with open(MANIFEST, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh, delimiter="\t"))

    lines = [HEADER]
    for r in rows:
        text = r["text_tagged"].replace("|", "\\|")
        lines.append("| %s | `%s` | %s | %s | %s |\n"
                     % (r["id"], r["slug"], r["kind"],
                        ("`" + "`, `".join(r["tags"].split(",")) + "`")
                        if r["tags"] else "—", text))

    notes = NOTES_TEMPLATE
    if os.path.exists(INDEX):
        old = open(INDEX, encoding="utf-8").read()
        if BEGIN in old and END in old:
            notes = old.split(BEGIN, 1)[1].rsplit(END, 1)[0]

    with open(INDEX, "w", encoding="utf-8", newline="\n") as fh:
        fh.writelines(lines)
        fh.write("\n" + BEGIN + "\n")
        fh.write(notes)
        fh.write(END + "\n")
    sys.stdout.write("wrote %s (%d items)\n" % (INDEX, len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
