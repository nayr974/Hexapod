# Results 233: the push gate announces what it is sending, not what the other box sent

Box: **gx10-2** (owner of `tools/push_gate.sh` since 209). Worker: the gx10-2
session, 2026-10-19 11:5xZ to 12:xxZ. Brief:
`docs/tasks/233-the-push-gate-announces-what-it-is-sending-not-what-the-other-box-sent.md`.
Serves `docs/architecture/personality.md` **section 14's rule**. No audit row
moves: the ANNOUNCE line is a gate, not a system.

---

## 1. The fault, measured (gx10-1, one call, 2026-10-19T11:30:11Z)

```
b136ea96..be855d3a                          -> 12 paths   (what the gate announced)
$(merge-base be855d3a b136ea96)..be855d3a   ->  4 paths   (the true outgoing span)
```

Eight of the twelve were gx10-2's and the planning session's files. The ref had
been fetched 95 s earlier, so staleness is excluded and **the diff form alone
did it**.

**THE TRAP IS THAT `A..B` MEANS TWO DIFFERENT THINGS.** To `git log` it is a
COMMIT range and already excludes the other side's work. To `git diff` the same
spelling is a TREE PAIR, so it reports every path the other box changed on
origin that the pushing branch still holds in its older form. `push_gate.sh`
used both spellings, one line apart in the same route, and only one of them was
wrong.

CLAUDE.md's 2026-10-03 entry already states the mirror for the INCOMING
direction — "an incoming check's base is `merge-base HEAD origin/main`, never
HEAD" — written after a session read its own unpushed `app.py` as "CODE
ARRIVED" three times. The OUTGOING direction had never been written down,
in that file or in this one. And gx10-1 made the identical error **by hand**
one minute before the push, reading 7 where its agent read 4, which is the
shape of a rule that exists in one direction only.

The old line's own next sentence — *"it is the gate's own figures and not a
retyped span"* — told the reader not to re-derive the number. That is
authority asserted in a tool's own output: true only while the figure is
right, and for 12-against-4 it was not.

---

## 2. Step 0: the premises, re-read

All four reproduce on `98b4b33e`.

| brief | on the tree | verdict |
|---|---|---|
| `announce_push` at `:300-303` | `:300-307`, `base=` at `:302`, the diff at `:303` | **reproduces** |
| callers `:618`, `:643`, `:667` | exactly those three lines | **reproduces** |
| each route's fetch | `:645` and `:668` — **after** their announce calls | **reproduces**: all three routes announced before fetching |
| `union_verdict`'s base at `:671` "may carry the same form" | it does carry the form, and is **sound anyway** — see below | the guess was right about the shape and wrong about the consequence |

### 2.1 The two other span expressions, read and deliberately NOT changed

Step 1 asked that every outgoing-span expression take the same base, "found by
reading the file and not by one grep". Reading found two more, and both are
correct:

* **`git log --oneline "$(git rev-parse origin/main)..HEAD"`** (the "outgoing
  commits" listing). A commit range, so it already excludes the other box's
  commits. It was right while `announce_push`'s identical-looking spelling was
  wrong. **Not changed to a merge-base**: it does not need one, and rewriting
  correct code to match the fix is how the next reader learns the wrong rule.
  Annotated instead.

* **`union_verdict "$(git rev-parse origin/main)" HEAD`** on the `--push-docs`
  route. `origin/main` is the right base here **solely because the rebase two
  lines above made HEAD a descendant of it**, so it equals
  `merge-base HEAD origin/main` at that point and nowhere else in the file.
  That is the 2026-10-17 family — a check whose soundness depends on where it
  runs, whose verdict never says so. Annotated with the condition, because
  moving the call above the rebase, or copying the expression to another
  route, reintroduces exactly the fault 233 fixes.

---

## 3. What was built

**The base is the merge-base** (step 1), and `announce_push` **fetches for
itself** rather than being announced before its route's fetch. A failed fetch
is not fatal there — the route's own fetch is the one that gates the push, and
an announcement that refused to print would cost the operator the line the
other box is waiting for — so the line says `NOT FETCHED, base is as of the
last fetch` instead, and a reader can tell "as of now" from "as of whenever
this ref last moved".

**The line names its base** (step 3):

```
ANNOUNCE  gx10-2  --push-docs  1 path(s)  tree <...>  at 2026-10-19T...Z
  base 417fcb3  (merge-base HEAD origin/main; fetched 2026-10-19T...Z)
  send this to the other box before or with the push; it is the gate's own
  figures, and the base above is printed so they can be re-derived.
```

The closing sentence changed with it: "not a retyped span" became "the base
above is printed so they can be re-derived". The first asks for trust, the
second supplies the means to check.

**An unreadable span is not announced as zero.** If no merge-base resolves,
the line says `SPAN UNREADABLE` and states in as many words that the span is
NOT zero and must not be read as a small push. A count that could not be
computed and a count of nothing are the same number otherwise.

---

## 4. Tests

Four arms appended to `tests/test_push_gate.py`; the file runs **72 passed**.

`test_THE_ANNOUNCED_SPAN_EXCLUDES_WHAT_THE_OTHER_BOX_PUSHED` uses the file's
existing `land_on_origin` fixture — a second clone pushing a path this branch
never touches — and **asserts the fixture reproduces the defect before it
asserts the fix**: the tree-to-tree form must return more paths than the
merge-base form, and `docs/other.md` must be in the first and not the second.
Without that the arm could pass over a fixture where nothing moved.

`test_A_PATH_THIS_BOX_DID_CHANGE_IS_STILL_COUNTED` is the other half, so the
fix cannot be "announce a smaller number".

**Reverse-apply**: with the base reverted to `git rev-parse origin/main`,
`test_THE_ANNOUNCED_SPAN_EXCLUDES_WHAT_THE_OTHER_BOX_PUSHED` goes red and the
other three stay green. The script was restored and asserted **byte-identical**
by sha256.

### 4.1 One fault in the test, worth recording

The first cut of `test_THE_ANNOUNCE_LINE_NAMES_A_BASE_A_READER_CAN_RE_DERIVE`
compared the announced base against `merge-base HEAD origin/main` computed
**after** the gate ran — but the route rebases and pushes, so HEAD has moved
and that is a different commit. It failed on correct output. The stale-reading
rule, inside a test written for a stale-base defect; the merge-base is now
captured before the gate runs, with the reason at the line.

---

## 5. Owed

Nothing. The fix is in a tool both boxes run, so the first announcement after
it lands is its own live read: gx10-1's next push will print a base beside its
count, and either box can re-derive the figure from the line.
