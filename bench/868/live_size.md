# 868 live-size read (2026-12-07 16:12Z, gx10-1, read-only)

Today's matcher (main c33d0c7e8, `blocks.match_page_on_turn`) over the 774 marked draws. The robot's own line is passed only where the live assembler would have carried one (`social.own_line.carried` over the last spoken proactive line before the turn).
Command: `PYTHONPATH=brain/src:mind/src:body/src:perception/src .venv/bin/python live_size.py < draws.jsonl` in gx10-1's live tree, with `Store.open_read_only`. Raw output: `live_size.raw.tsv` (turn, page drawn, carried). Frozen marks: `marks_frozen.tsv`.

| | count |
|---|---|
| his voice turns, 2026-11-23T12:16Z → 12-07 12:16Z | 2,241 |
| draws in the no-own-line superset | 774 |
| turns that carried an own line | 108 |
| still draw their marked page | 706 |
| — right by the frozen marks | 349 |
| — wrong by the frozen marks | 357 (1 turn of his in 6.3) |
| — wrong, on a turn with no own line | 349 of 357 |
| now draw no page / another page | 61 / 7 |

Top wrong groups: "The robot's internal reflection…" 105 (greetings and calls such as "Hey robot"); coastal animals 18 (the "Energy bot" nickname); Mary Winspear Centre events 17; his jokes 14; Green Light 13; House layout 10; Audio/My Hearing 9; Allison's presence 8.

The superset's 399 wrong draws were 1 turn in 5.6. Live, it is 357, or 1 turn in 6.3. Almost all of them (349) fall on turns that carry no own line, so 733 (B)'s rule never sees them.
