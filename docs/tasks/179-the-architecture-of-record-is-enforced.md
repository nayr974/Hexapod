# Task 179: the architecture of record is enforced by a gate, not by prose (gx10-2, after 175, before 177)

Box: gx10-2 (a tool and its tests; it builds tools). Results:
`docs/results/179-the-architecture-of-record-is-enforced.md`. Author: the
planning session, 2026-10-14. **Serves `docs/architecture/personality.md`
section 13** (conventions for a new system) and its maintenance contract.
Ryan, 2026-10-14 17:5xZ, verbatim: "What needs to be enforced is that this
document is maintained and used as a guide / reference for our work."

## Why a gate

The convention (CLAUDE.md, 2026-10-14) says a brief names the section it
serves and a landing moves the audit row. A rule that lives only in prose is
the kind this project has watched fail (the census rule had no caller for ten
days; `four_gates.sh` exited 0 on red). The document is used only if a push
that ignores it goes red.

## Steps

1. **`tools/record_check.py`**, stdlib only, run by `make lint` after the
   shadow lint (so every receipt and every push gate runs it), exit 0 or 1,
   printing its population (files scanned) before its verdict. Checks, each a
   function with a test that drives it red on a planted input:
   - **Every brief numbered 176 or higher under `docs/tasks/` names a section
     of `personality.md`** with the words `Serves` and `section <n>` (or
     `section <n>.<m>`), and the section exists in the document's headings.
     Briefs before 176 are exempt by number, not by date. A brief that serves
     no section says so explicitly, `Serves: none` followed by a reason on
     the same line (receipt tooling, a network fix), and the check accepts
     the statement and never the absence (brief 180 is the first such).
   - **Every results file numbered 176 or higher under `docs/results/` mentions
     `personality.md`** (the audit row it moved or the sentence saying no row
     changed and why).
   - **The audit's status column holds exactly one of `LIVE`, `BUILT-OFF`,
     `NOT BUILT`, `READ OWED`** on every row of section 14's table; a fifth
     word or a qualifier in the column is red.
   - **Every section a brief or an audit row cites exists** in the document.
   - **The document's audit date is not older than the newest file under
     `docs/results/` numbered 176 or higher** whose text says a row moved
     (a landing that moved a row re-dates the audit line in the same push).
   - **No faculty is dropped silently**: every `BRAIN_MIND_*` and
     `BRAIN_SOCIAL_*` knob name read by `MindConfig` and the social layer's
     config appears somewhere in `personality.md` (a knob that gates a faculty
     the vision does not mention is a system nobody is maintaining). Read the
     knob names from the dataclasses by AST, not from a hand list.
2. **The tool is seen to fail first**: one planted brief without a section,
   one planted results file without the mention, one planted fifth status
   word, one planted knob absent from the document; each red with the file
   named; then the real tree green. The population count is asserted non-zero.
3. **`make lint` calls it** as its last step; `tools/push_gate.sh` and
   `tools/four_gates.sh` inherit it through `make lint` with nothing else to
   change (verify by reading both; a direct call added nowhere).
4. **The check-in's half** is the planning session's and not this brief's:
   the hourly check-in reads, for each push since the last one that touched
   `brain/`, `mind/`, `perception/`, `body/` or `deploy/`, whether its brief
   names a section and whether `personality.md` changed in the same push, and
   says so in one line.

## Out of scope

- The content of any audit row (the boxes move rows at their landings).
- Enforcing prose quality.

## Acceptance

- Results 179 with the four planted reds and the green run's population;
  `make lint` red on a brief that names no section; the receipt green.
- Report once at done.
