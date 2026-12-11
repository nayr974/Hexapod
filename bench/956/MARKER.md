# Brief 956: the measure, numbers and ids only

Kept for the Qwen4 migration checklist: the same 80 moments can be remade on a
new Tier B and marked the same way. Nothing here holds a thought, a turn's
words or a marker's reason.

## Files

| file | what | rows |
|---|---|---|
| `moments.json` | the 80 moments: `item`, `ledger_id` (the original `subconscious.thought` row), `at` | 80 |
| `marks.json` | first measure, the live thoughts, window 6+2 turns around the cited turn | 80 |
| `marks_remade_shown.json` | 956 first build (1ccdc384f), window = the shown lines | 42 |
| `marks_r2.json` | 956r2 (d243cd9dc), window = the shown lines | 56 |
| `marks_c.json` | 956c (eb31a2885), window = the shown lines | 38 |

Each mark file is `[{item, mark}]` as the marker wrote it. The first file's
`item` is the moment's; the remade files number the remade turn-citing
thoughts in their own order (fewer than 80: a remade pass that kept no
turn-citing thought has no row).

Counts from these files:

| run | right | small_misread | not_in_turns | who_swapped | n |
|---|---|---|---|---|---|
| first measure | 43 | 16 | 17 | 4 | 80 |
| 956 first build | 29 | 9 | 3 | 1 | 42 |
| 956r2 | 33 | 17 | 5 | 1 | 56 |
| 956c | 24 | 5 | 5 | 4 | 38 |

Each count is the number of rows with that `mark` in that run's file.

## The marker's instruction

One mark per thought, from four. The marker sees the thought and the WINDOW:
for the first measure the cited turn with the 6 lines before and 2 after;
for every remade run EXACTLY the lines the pass was shown (the remake tool's
`shown_lines`), nothing more.

- `right`: everything the thought says about the talk is true of the window:
  who said what, what came first, whether and how often a thing was repeated.
- `who_swapped`: the thought gives a line to the wrong speaker (his words as
  the robot's, the robot's as his, another speaker's as his), or inverts who
  repeated whom.
- `small_misread`: the speakers are right but a detail is not: a count
  ("again", "a third time") the window does not hold, an order ("after")
  against the window, a reason or an act word (typed for spoken) it does not
  show.
- `not_in_turns`: the thought's claim is not in the talk at all (a camera
  clause riding a turn's cite, or a thing no line says).
