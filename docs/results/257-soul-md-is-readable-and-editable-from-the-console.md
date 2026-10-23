# 257: SOUL.md is readable and editable from the console, by Ryan's hand

Box: **gx10-2** (`brain/context/bootstrap.py`, `brain/console/soul.py`,
`brain/console/api.py`, `console/index.html`); gx10-1 publishes and reads
step 6. Brief:
`docs/tasks/257-soul-md-is-readable-and-editable-from-the-console.md`.
Ryan's ask, verbatim: *"I'd like to see and be able to edit the soul.md file
through the console"*.

**No audit row moves on this push.** It serves
`docs/architecture/personality.md` **11** (the console) and **7.1** (the
identity files are Ryan's and a hand's, never rewritten at runtime); the
rows are annotated when gx10-1 publishes, because until then nothing the
robot runs has changed.

---

## 1. Step 0: the premises, and they hold

Unusually for this week, all four reproduce.

* **One call site.** `load_bootstrap` is called once, from
  `context/assembly.py`'s `self.files` line, at construction. So an edit
  through either door is inert until a gated restart. 257 does not change
  that; it makes the difference VISIBLE.
* **The console's auth** is one bearer token compared with
  `hmac.compare_digest`, and the 202 convention for `restart_required` is
  `knobs.py`'s, which these routes reuse verbatim rather than inventing a
  second shape.
* **The state directory** `~/.local/state/hexapod/` is already the brain's
  own — the wipe backups, the gaze file and the onset file live there.
* **No runtime writer reaches `prompts/`.** 184 counted 26 filesystem-write
  primitives across the four src trees and 0 reaching it.

## 2. The design in one line, and why it is not the obvious one

**The write goes OUTSIDE the worktree.** `<state>/prompts/SOUL.md`, not
`prompts/SOUL.md`.

The obvious implementation writes the tracked file. It cannot: the live tree
on gx10-1 takes commits **by `git pull` alone** (CLAUDE.md), so a console
write into the worktree would leave it dirty and break every publish after
it — a receipt's `dirty-lines-before` would be non-zero on the next window,
and the box that edits its own soul would stop being able to receive code.

So `load_bootstrap` reads `<state>/prompts/<NAME>.md` when it exists and the
tree copy otherwise, **per file**, and records on each `BootstrapFile` which
copy it took and the sha of the text that was loaded.

**7.1 is satisfied rather than bent.** The file stays Ryan's; the model still
has no path to either copy; the one writer added is behind the console's
bearer token, which is a hand. A test extends 184's pin to the override
path by AST: no module outside `soul.py` and `bootstrap.py` reaches it with
a write primitive.

## 3. The three things that can disagree, which is the point of the GET

`GET /api/soul` answers with all three rather than one:

| | what it is |
|---|---|
| `text`, `source`, `sha256` | what the RUNNING brain loaded |
| `override` | what is on disk in Ryan's copy now |
| `tree` | the tracked snapshot now |

`restart_required` is **the override on disk differing from what is
running** — not from the tree. An override identical to the running text
needs no restart even though it differs from the tree; one that differs from
the running text does, whatever the tree says. A test drives exactly that
case, because it is the one a tree-comparison would get wrong.

The effective text is taken from the `BootstrapFile` the assembler built its
prefix from and is **never re-read from disk here**: re-reading would answer
a question about the filesystem while appearing to answer one about the
robot.

## 4. The write

* **Atomic**: a temp file in the same directory and `os.replace`. Not
  tidiness — a partial write here is a partial IDENTITY, and the brain reads
  this file at boot without a second opinion. The temp file cannot go to
  `/tmp`, because `os.replace` is atomic only within a filesystem.
* **Bounded at 32 KiB**, about four times the tracked snapshot's 3,511 bytes
  and far below `MAX_TOTAL_CHARS`'s 150,000 — which is the number the bound
  exists to keep him away from, because that one **truncates silently**
  rather than refusing. The prefix is rendered on every turn, so a long
  SOUL.md is a cost per turn and not per edit.
* **A byte-identical body is a no-op**, 200 and nothing written. Re-saving an
  untouched editor has asked for nothing, and writing would spend a kept copy
  and a ledger row on it.
* **The previous override is kept** as `SOUL.<utc stamp>.md` and **no route
  deletes one**. The way back is a PUT of the tree copy, read through
  `GET /api/soul?source=tree` — so a revert leaves the same audit trail as
  any other edit, and every state the file has been in is recoverable by a
  hand and none of it by a model.
* **202 with the knobs' own note** when something was written; 200 for a
  no-op, because nothing is pending.
* **One ledger row**, `console.soul_write`: bytes, sha8, whether a copy was
  kept. **Never the text** — this file is Ryan's account of what the robot
  is, and a ledger row is read by the console, by a results file and by the
  other box.

## 5. An unreadable override falls back rather than deleting the file

A directory where `SOUL.md` should be, a permission error, a bad mount: the
loader takes the tree copy and the robot comes up with a soul. The identity
files are what the robot IS, and a loader that dropped a file it could not
read would let a mistyped edit boot a robot without one. Driven by making
the override path a directory.

## 6. `/health.bootstrap_files`

Name, source, sha and bytes, per file, declared in `HEALTH_WRITES`. **The sha
is of what was LOADED**, so a reader can answer "is the robot running his
edit" from the surface. A sha read from disk here would report a pending
edit as though it were running, which is the one question the key exists to
answer.

## 7. The page

A **Soul** view in the console: the effective text, a source badge (*running:
your copy* / *running: the tracked copy*), a pending badge, the three shas
and byte counts, the size bound, and an editor with Save and "Load the
tracked copy".

`restart_required` is shown **from the GET on every load**, so an
unpublished edit is visible rather than inferred. **The page does not restart
the brain** — that stays gx10-1's gated route, which is the knobs
convention.

## 8. What this does not do

* **It does not make an edit live.** One call site, read once at boot. A save
  is pending until a gated restart and the page says so.
* **It does not take a filename.** `SOUL` is a constant, not a route
  parameter: every identity file is reachable by the same mechanism, and a
  route that took a name would be a write primitive aimed at an arbitrary
  path under the state directory — a larger thing than the ask.
* **It does not delete.** No route removes an override.

## 9. Owed

* **Step 6, gx10-1**: the restart step line, `/health.bootstrap_files` read
  before and after, and then Ryan's first edit as the read — the ledger row,
  the health sha changing at the next restart, and the prefix aligner's
  total before and after (104's instrument).
* **The 11 and 7.1 rows** are annotated at the publish, not here.
