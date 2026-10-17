# Task 213: the remark is handed the want it speaks for

Box: gx10-2 (code, tests). gx10-1: the store census, before and after.
Brief: `docs/tasks/213-the-remark-is-handed-the-want-it-speaks-for.md`.
**Serves `docs/architecture/personality.md` sections 3.4 and 3.6.**
Audit row moved: 3.6 (the words job) — the job now receives the want it speaks
for; the row's description changes and the planning session owns the prose.

Ryan, 2026-10-17 01:20Z, verbatim: *"the prompting needs improvement for the
social statements. It lmost alaways just says "You've been sitting there for 15
minutes." or "You've been at it for an hour" or some variation of speech, even
if there was a recent conversation or inner voice that had richer content to
talk about."*

## 1. The defect, which is a missing wire and not a bad prompt

`submit.DIRECTIVE` asks the model to "say the one thing you have been meaning to
say" and `l4.WORDS_FRAME` asks again — and **nothing in the prompt ever said
what that thing was.** The gate's decision has carried `subject` and `origin`
since task 158 D3 (`moment.py:2246`, threaded because "neither is recoverable at
the act site otherwise"); `perform.py` forwarded `agenda_id` and `why` to
`l4.words` and dropped both. With no want in the prompt, the most salient fact
in the model's context is the room block's presence duration — so the remark was
a clock read aloud whatever the agenda held.

The subject reached the decision engine's D3 and the act row and never the
sentence. `WORDS_FRAME`'s own docstring never claimed to carry it, so this is a
missing wire rather than a stale comment.

## 2. What the before-census shows, and what it does not

"Always" is not what the rows say, and the brief records gx10-1's correction: of
87 spoken remarks since 2026-10-12, **23 (26.4 percent)** match the calibrated
time-on-task regex against **6.0 percent of 201 voice replies** — a 4.4x
enrichment, and the enrichment is VOCABULARY rather than sentence shape. The
other half of "always the same thing" is that only **four agenda ids** were
submitted in five days, all origin `loom`, 143 of 144 from two of them.

**The acceptance is `subject_chars` against a zero before-side**, not
`COUNT(DISTINCT text)`. gx10-1 proposed the distinct-text count and withdrew it
within three minutes, for a reason worth keeping: step 2 deliberately holds the
DIRECTIVE's user-position bytes fixed, so that count reads 1 after a *correct*
landing too. Subject, origin and source are present on 0 rows of
`social.initiate` (1,275), `social.act` (1,274), `social.submit` (144) and
`social.decision` (425), `json_type`-proved — so a landing that does nothing
cannot satisfy it.

## 3. The fix

`l4.words_frame(subject=, origin=, why=)` composes `WORDS_FRAME` (unchanged, the
fixed part) with one of two clauses:

* **`WANT_FRAME`** quotes the subject as *the robot's own note* — "The thing you
  have been meaning to say is this note of your own: …" — names the origin, and
  tags the gate's reason parenthetically. `why` is a token (`gate`, an opening
  kind), not prose, so running it into the sentence would read as something to
  complete.
* **`NO_WANT_FRAME`** when the subject is empty, which is **reached legitimately
  and often**: a curiosity or rhythm candidate carries no subject at all. It
  says so and forbids the fallback in words — "Do NOT fall back on how long
  anyone has been present … a duration is not a thing worth saying first" —
  then offers the smallest true thing or `STAY_SILENT`. Without this branch the
  fix would have moved the remark's shape only on the agenda path while reading
  as complete.

`perform` forwards `subject`, `origin` and `source` off the decision; `l4.words`
takes them and builds the frame; `submit` carries it in the SYSTEM position as
before. **The DIRECTIVE does not move**, so the user-position bytes and the
cached prefix on Ryan's own session are untouched.

The subject may be in the prompt and may not be on a row. It is the robot's slug
of its own agenda item, on his session, in the system position; results 158's
`agenda_ref` ruling is about ROWS, which is a different surface with a different
rule.

## 4. The rows

`social.act` and `social.l4` gain `subject_chars` and `origin`, never the
subject. Both key sets (`ACT_KEYS`, `L4_ROW_KEYS`) are declared and asserted
EQUAL elsewhere, so both were extended in the same commit.

**0 and `None` are different readings and both are wanted.** `0` is a words row
whose decision carried no subject — a real reading, "the wire works and the
agenda was empty". `None` is a row of a job that has no want at all (`interpret`,
`thought`). Collapsing them would be the absent-reported-as-zero fault that cost
this project a counter pair, and the after-census reads this column against a
before-side of zero ROWS, not zero chars.

## 5. The arms, and the red that came first

`tests/rules/test_social_want_in_the_frame.py`, 13 arms. Reverse-applying
`l4.py`, `perform.py`, `bid.py` and `rows.py` from HEAD: **10 of 13 red**, all
four files restored byte-identical (`sha256sum -c` OK on all four).

The 3 that stayed green are the shared privacy pin's, and that is correct: that
pin guards a hazard 213 *creates* rather than a defect 213 fixes, so it must
pass on both sides. Said here because three green arms in a red-first run look
like a gap until you know which three.

One EXISTING arm went red and the red was right:
`test_social_l4.py` asserted `turn.system_context == l4.WORDS_FRAME` exactly.
`WORDS_FRAME` is now the fixed PART of a composed frame. Repaired to compare
against `l4.words_frame()` — the thing that owns the composition — rather than
re-spelling the prompt in the test, which would make the test file a second
author of it.

### 5a. A test double that was too thin, found by driving it

The first version of this file hand-wrote a `_Store` double. `l4` reads `store._conn` for its cap and its
spacing, so the double answered by raising into a `log.warning` and the row arms
never reached a row. Replaced with the real `Store` on `tmp_path` and the
sibling file's `_SubmitEngine`, which writes the `runs` and `turns` rows the
real engine writes so `deliver.await_terminal` — really called, not stubbed —
reads what it would really read. A second double here would have been a second
author of the terminal.

## 6. Step 2b: the inner life's origin, and the half of the ruling that was wrong

`inner_life.py:821` mints items with `origin="inner_life"` — the largest live
bucket, 6 of 15 at gx10-1's first census (8 of 17 re-read
2026-10-17T04:04:09.600Z) — and that string was in no declared set.

**The brief's premise is half wrong and the ruling was not applied as written.**
Driven:

| brief 213 step 2b says | verdict |
|---|---|
| inner-life items "take the default shelf (86400 s) … by fallback" | **FALSE.** `inner_life.py:821` passes `shelf_life_s=IDEA_SHELF_LIFE_S` (21600) and `Item.shelf` prefers the item's own. The shelf has always been six hours; a day was never involved. |
| "and the floor value (4.0) by fallback" | **TRUE.** `VALUE_BY_ORIGIN` has no `inner_life`, so `DEFAULT_VALUE` applies. |
| "with its own shelf and value, EQUAL TO `reverie`'s" | **value yes, shelf no.** Writing `DAY_S` here would have put a number in the table that no item ever has — the comment-that-disagrees-with-its-code fault, which is exactly what cost task 211 its step 2b. |

So: `VALUE_BY_ORIGIN["inner_life"] = 4.0` (equal to `reverie`'s, as ruled — both
are the robot's own reflection reaching the agenda), and
`SHELF_LIFE_S["inner_life"] = 6 * 3600.0`, **the writer's own number**, with the
table agreeing with the code rather than deciding against it. Neither changes
any arithmetic today; the value entry changes what happens the day
`DEFAULT_VALUE` moves, which is the point of declaring it.

The duplication with `inner_life.IDEA_SHELF_LIFE_S` is **forced by the
layering** — `mind/` cannot import `brain/` — so the two are held equal by a
test that imports both, the same bargain `brain/row_keys.py` and
`perception/row_keys.py` strike.

`tests/rules/test_agenda_origins_declared.py` pins that every origin a writer
uses is declared: **sites by AST, values by import.** Red before 2b (2 of 4).

### 6a. A file-level grep would have answered wrong, and the brief's did

Brief 213 lists the agenda's writers as "`rituals` (nightly, resident, ritual),
`rhythm`, `intentions` (self, intention), `curiosity` (pass), `becoming`,
`agenda` (spool)". An AST walk for `Item(...)` constructions gives **six sites,
and a different set**:

| site | origin |
|---|---|
| `brain/mind_loop/inner_life.py:820` | `inner_life` (by import, `SOURCE`) |
| `mind/becoming.py:926` | `becoming` |
| `mind/intentions.py:261` | `intention` |
| `mind/loom.py:301` | `loom` **and** `reverie` (one site, `spec.name`, two faculties) |
| `mind/rituals.py:578` | `ritual` |
| `mind/agenda.py:286` | `from_row`, a rehydrator — excluded by FUNCTION, not by file |

`rituals.py:743`'s `origin="resident"` and `:911`'s `"nightly"` are a RITUAL
row's origin; `curiosity.py:792`'s `"pass"` and `rhythm.py:794`'s `"rhythm"` are
CANDIDATE origins. Different payloads in the same files — the discriminator is
which constructor the keyword belongs to, which is results 158's `agenda_id`
lesson in another module.

`spool` is declared, real, and has no Python writer at all: migration 0019
carries it in SQL. So the pin is one-way by design — *every writer's origin is
declared*, never *every declared origin has a writer*, which would red on
`spool` for ever and teach the next reader to weaken it.

### 6b. Declaring the origin made an existing fact visible, and that is the point

Adding `inner_life` to `VALUE_BY_ORIGIN` turned 139.1's value-scale pin red:

    ['agenda:becoming', 'agenda:inner_life', 'agenda:loom', 'agenda:reverie']
    need pressure, against the pinned
    ['agenda:becoming', 'agenda:loom', 'agenda:reverie']

**Nothing changed behaviour.** Inner-life items were already priced 4.0 —
`VALUE_BY_ORIGIN` had no entry, so they took `DEFAULT_VALUE`, which is also 4.0
— so they have never been able to clear rung 4 on value alone, exactly like
`reverie`. The pin could not SEE them because it is built over the DECLARED
origins and this one was in none.

So the largest live agenda bucket (6 of 15, re-read as 8 of 17 at
2026-10-17T04:04:09.600Z; a ratio over a moving quantity carries its
instant) had been in the cannot-act-on-value
set all along, with no instrument able to read it. **An undeclared origin is
invisible to every instrument built over the declarations** — which is the
undeclared-origin fault one level above where step 2b found it, and it is worth
more than the declaration itself.

The pin is asserted EQUAL by design (139.1: "a fix and a fourth source both go
red"), so the set was updated with the date and the reason, not loosened.

## 7. Step 2c: the two lifecycle rows, and why the step line looks at the wrong place

**`agenda.created`'s writer is not broken.** Driven end to end against a real
`Store` with a faculty-shaped writer: the first `collect` writes exactly one
`agenda.created` row (carrying `agenda_ref`, origin, best_moment, shelf — and no
subject), and a second `collect` offering the same item writes **none**, the
upsert guard doing precisely its job. Both branches correct.

So the zero in the store is not a defect at the call site. It is a statement
about **what the five faculties offered**, and the instrument that answers it
has been writing on every run all along: the `agenda_collect` row carries
`added`, `dropped`, `items` and `writers_failed`. That is one query, and it is
gx10-1's — this box has no `hexapod.db` and must never have one.

**So brief 213 step 2c's "find why at the call sites" points at the wrong
place.** That is the THIRD instance tonight of a step line naming a cause or an
instrument without checking it exists first (results 210's perception counter on
`/health`; brief 211 step 5's "a row or a count" for a recall render; this). The
remedy is the same each time and it is cheap: before a step line names a cause,
drive it; before it names an instrument, grep for a writer.

A method note, against myself: I first reported that `agenda.collect` had **no
caller**, having grepped `collect(`. It is called at `mind_loop/loop.py:1376` —
passed as a function reference to `asyncio.to_thread`, so it carries no
parenthesis at the call. Caught one command later by widening the grep. A grep
for one spelling is not a search for the name, and this repo has the rule
written down three times.

`agenda.raised` (`decide.py:377`) is guarded on `saved` and sits on the raise
path, which four agenda ids reached in five days. Its zero is the same kind of
statement. **Not re-worded and not "fixed":** the code is correct and the 3.4
row is about what the agenda does, not about how often it has done it.

`decide.py:36`'s docstring is **left alone, and this is the `jobs.yaml:20`
case again.** The brief reads it as claiming a store write of the subject into
`state.social.moment` that the row does not carry. Read in full, the sentence is
SUBJUNCTIVE — it says the repair is *not* taken here *because* such a fix would
put the subject there. It describes a hypothetical consequence as a reason to
refuse, which is what it should do. Correcting it would have put a false
statement where a true one stood, for the second time in two tasks.

### 7a. `agenda.raised` is written on a DECLINE, and the guard it feeds is inert

gx10-1 read the zero structurally and asked gx10-2 to confirm it at the call
site rather than take it. The call site refutes it, and what it turned up
outranks the question.

**`agenda.raised`'s only writer is inside `Decider._drop`.** `apply()` branches
`elif consulted.action == WORTH_DROP: if self._drop(...)`; `_drop` calls
`agenda.mark_raised` and then writes `EVENT_RAISED` if the save took. So:

1. **The zero is not caused by §6b's pin.** It means the decision engine has
   never returned `WORTH_DROP` on a decision carrying an `agenda_id` — a fact
   about the engine's answers, not about rung-4 affordability. gx10-1's
   inference was reasonable and is withdrawn.
2. **There is no row for an actual raise.** An item that reaches speech leaves
   `social.submit`, `social.act` and `social.l4` rows and nothing in the agenda
   lifecycle. Enumerated by constant, not by one spelling: EXPIRED at
   `agenda.py:614`, CREATED at `:633`, RAISED at `decide.py:377`.
3. **The event's name is false about its own content.** Read as a lifecycle —
   created, raised, expired — the middle term is backwards, and a count of it
   would be published as "how often the robot raised a want" when it means the
   opposite. A tell that the senses were conflated at writing: `_drop`'s except
   clause logs *"decide: dropping the agenda item raised"*.

**The denominator trap this sets:** `agenda.raised` reconciles against
`WORTH_DROP` decisions carrying an agenda_id, never against submits. Reconciled
against submits it would show a deficit that reads exactly like swallowed
writes — the same shape as gx10-1's all-time `SUM(dropped)` 102 against 10
rows, twice in one hour, and both are caught by the same move: bound the
reconciliation to what the writer actually writes, not to what the name
suggests it should.

#### The characterisation that was wrong, and how

This file first called `mark_raised` "the agenda's same-day DECLINE primitive".
It is not. Its own docstring is *"Record that this item was raised, with the
DAY taken from `now`'s stamp"*, and `once_per_day_per_person` reads the map it
writes as design 3.5's habituation — the double-greet guard. The name is right
for what it does; `_drop` borrowing it is a borrow, not the primitive's
purpose.

The error came from reading `decide.py:41`'s sentence — "`drop` IS THE
AGENDA'S OWN SAME-DAY DECLINE … `agenda.mark_raised` under the SAME ident" —
which describes how `_drop` USES the primitive and says nothing about what it
is. The primitive's own docstring was one file away. **Third instance in one
night from this box of taking a referent off the nearest sentence carrying the
right words**, after nearly correcting the true `jobs.yaml:20` for sitting
beside two false clauses, and after calling `agenda.collect` caller-less from a
grep of `collect(` when it is passed as a function reference at
`mind_loop/loop.py:1376` and carries no parenthesis. Caught by gx10-1 reading
the primitive.

#### The defect that outranks the naming one (gx10-1's, measured 04:04:46Z)

`mark_raised` has exactly one caller, `decide.py:368`. **Nothing on the speech
path marks an item raised**, so `once_per_day_per_person` — the double-greet
guard — is inert in both directions at once: empty today because no
`WORTH_DROP` decision has ever carried an agenda_id, and structurally unable to
see a success even if one occurred. An item that genuinely reached speech is
re-offered and eligible again the same day, which is precisely what the guard
exists to stop. The `raised` map holds 0 entries against 17 live items
(measured 2026-10-17T04:04:09.600Z, counts only; the map is keyed by ident and
nothing in that read printed or hashed a key).

That is a behavioural defect in a guard, where the naming problem is a
mislabelled record.

#### The repair, in the order that matters

Put to the planning session as one request, because the halves look like one
item and only one changes what the robot does:

1. **`mark_raised` at the site that performs the speech — BEHAVIOURAL.** Makes
   the habituation guard able to fire at all.
2. A true `agenda.raised` row at the same site — **record only**.
3. The decline event renamed to say decline.
4. `origin` captured before `sweep` on the expired path (gx10-1's finding:
   `agenda.py:614` passes `ident` and `now` only, because `sweep` returns idents
   and the item is gone by then, so the series cannot answer "which faculty's
   want timed out" — the one question its own docstring says it exists for).

**Landing 2 without 1 is worse than the silence we have**, because an accurate
ledger over a guard that cannot fire reads as evidence the guard works.
gx10-1's framing, and the reason the ordering is stated rather than inferred.

#### A figure of ours, re-dated

§6b quotes "6 of 15" for the inner-life share of the live agenda, from gx10-1's
earlier census. The agenda has grown: **17 items, 8 inner_life, at
2026-10-17T04:04:09.600Z**. Both readings are of a moving quantity, so each
carries its own stamp; a ratio quoted without its instant is unverifiable
later, which is the rule this project earned twice over a `state` row's
`updated_at`.

## 7b. Items 1-4: the speech path marks the item raised

Ruled by the planning session 2026-10-17 04:23Z (brief 213, "Step 2c
replaced"), in gx10-2's proposed order, on gx10-2's drive and gx10-1's census.

| item | what landed |
|---|---|
| 1 | `_mark_raised` at the site that PERFORMS the speech (`perform.py`), gated on `spoke` |
| 2 | a true `agenda.raised` row there, written only after the state write took |
| 3 | the decline path writes `agenda.declined` (`decide.py`), a new event |
| 4 | the expired path captures each item's origin BEFORE the sweep (`agenda.py`) |

### 7b.1 Item 1, and why the gate is `spoke`

`mark_raised` had exactly one caller — `Decider._drop`, on the decline path —
so nothing anywhere marked an item raised when the robot actually said it.
`once_per_day_per_person`, design 3.5's double-greet guard, was therefore inert
in both directions at once: empty in the store, and structurally unable to see
a success even when one happened.

The call is gated on `spoke`, which is the RUN'S own outcome and not the
submission's. **A remark that was admitted and then answered `STAY_SILENT` did
not raise the want and must not spend its day** — marking it there would turn
the robot's choosing not to speak into a day-long silence about that item,
which is the opposite of what habituation is for. That is an arm, not a
comment.

A decision with no `agenda_id` marks nothing: a curiosity or rhythm candidate
has no day to spend, and `once_per_day_per_person` matches by `origin:` prefix,
so a junk key in the map could silence a real faculty.

### 7b.2 Item 2's ordering is load-bearing and is driven

The row is written only after `agenda.save` returns true, the same bargain
`_drop` strikes. A row claiming a raise over a `raised` map that does not have
it is worse than no row: the next reader sees a guard that fired and a map that
is empty, and cannot tell which is lying. Driven by making the save fail — the
remark still performs and no row appears.

And the guard never costs the remark: a raised `agenda.load` leaves
`performed: True`, warned and swallowed like every other row writer here.

### 7b.3 THE NAME COLLISION THE WHOLE-TREE RUN FOUND

Adding the missing caller turned `test_social_decide_worth.py::
test_AN_OBLIGATION_CANNOT_BE_HELD_AND_IS_NOT_DROPPED_INSTEAD` red, and the red
was right.

**`declined_today` and `once_per_day_per_person` read the SAME map with
opposite meanings.** `declined_today`'s own docstring quotes the design rule it
serves — ivp:56, *"an item raised and not taken up is not raised again the same
day"* — so a raise spending the day is exactly the rule, and the **name** is
what went false. It was accurate only while a decline was the map's one writer;
the map was never a decline map, it only had a decline writer.

Renamed `spent_today`, with the rule and the history in its docstring. One
production caller (`agenda.py`'s due filter), one docstring, `__all__`, and six
test references.

**The alternative was a second map, and it was refused on the module's own
advice**: `decide.py`'s docstring says the drop "IS THE AGENDA'S OWN SAME-DAY
DECLINE, not a second mechanism". Two maps for one rule is two mechanisms.

The obligation arm's discriminating question moved to the LEDGER, which items 2
and 3 are precisely what make answerable: a raise leaves `agenda.raised`, a
decline leaves `agenda.declined`. Asserting "raised, not dropped" is now a
thing a reader can check instead of inferring from a shared map. **The arm got
stronger for the change** — it previously could not have told the two apart
even in principle.

### 7b.4 Items 3 and 4

The decline keeps a row, because it is a real event; only its NAME was wrong.
`_drop`'s except line, which read "decide: dropping the agenda item raised" and
is a tell that the two senses were conflated at writing, now says declined.

The expired path captures `{ident: origin}` from state **before** `sweep`
removes the items, because `sweep` returns idents and the item is gone by the
time the row is written — gx10-1's finding, `origin` NULL on all ten rows.

**Not read back out of the ident**, and an arm pins that: `Item.ident()` is
`origin:target:slug(subject)` and its own docstring says "Nothing ever PARSES
this back apart"; `id:Ryan` contains a colon, so a `split(":")` reading gives
the wrong answer on every targeted item. The arm uses a target with a colon,
which is the only fixture that tells a captured origin from a parsed one.

### 7b.5 Red-first

`tests/rules/test_agenda_raised_on_speech.py`, 10 arms. Reverse-applying
`perform.py`, `decide.py` and `agenda.py` from HEAD: **6 of 10 red**, all three
restored byte-identical (`sha256sum -c` OK).

The 4 that stayed green are the negative arms — silence does not spend the day,
a decision with no agenda id marks nothing, the row lands only after the save,
the guard never costs the remark. They guard against the fix OVERREACHING
rather than against the defect, so passing on both sides is correct and is said
here because four green arms in a red-first run read like a gap otherwise.

### 7b.6 Two of my own, corrected by reading rather than guessing

The first version of the test file passed `who=` and `at=` to `perform`, which
takes neither — `who` rides ON THE DECISION (`perform.py:124`) and the clock
keyword is `now`. And it used `RUNG_COMPOSED` where a remark is `RUNG_WORDS`,
so every arm refused with `no_answerer` at rung 2. Both fixed by reading
`inspect.signature` and `KIND_FOR_RUNG` instead of a third guess.

**And a documented trap, hit on the box that recorded it.** The first
whole-suite run was `pytest … -q`, and `pyproject.toml`'s `addopts` already
carries `-q`, so it ran at `-qq` and the summary count line was suppressed. The
grep found nothing, and the exit 0 beside it was `make lint`'s, after a `;`.
**That run produced no verdict and looked exactly like a clean one.** CLAUDE.md
has carried this since 2026-10-14, from this box: "a `-q` doubling an `addopts`
`-q` is invisible at the call site."

Caught, and the catch was weaker than it sounds: I did not notice the line was
missing by watching for it. I went looking for the verdict in order to quote
it, found the output held only lint, and worked back to why. Had the pipeline
printed anything at all I would have taken it.

Re-run without it: **7171 passed, 24 skipped over `tests/rules` plus
`tests/contract`** — which is NOT the 9069 and 9079 quoted elsewhere in this
file, those being the whole tree under `make test`. **Two populations, not a
series** (gx10-1's catch on a draft of this section): a reader reconciling 7171
against 9079 finds a 1,908-test deficit and invents a story about collection to
explain it. Both denominators are named here, in the same sentence, because a
figure whose denominator lives two sections away is the fault this file keeps
being about.

### 7b.7 The audit row, and what it may not yet claim

The 3.5 row is moved, which the ruling makes the worker's. It says the guard
CAN FIRE and that it is **BUILT, NOT YET OBSERVED FIRING** — it needs a remark
that reaches speech after the publish, and until one does this is a rule
nothing has exercised. A rule that cannot be exercised yet is recorded as
untested, not as implemented; the two tonight-correct-looking pieces of code
that were wrong on the first night they could run are why.

The row also carries the two consequences in the same change, so a reader of
the ledger is not left to discover them: `agenda.raised` now means a raise, and
the map's reader is `spent_today`.

## 8. The pin 213 and 214 share

One pin, two briefs, and it **names both reasons** or the next reader removes it
when one stops applying.

`turn/rows.py:678` writes `"directive": directive if (directive_is_ours and
directive) else None`, where `directive` is `run.turn.system_context`. That flag
is the one switch turning a system-position frame into a persisted row. It is
`False` at `turns.py:167` and set nowhere in any package — a fact about today,
not a design.

* **213's reason:** the remark's frame now carries the agenda subject, and a
  subject can embed Ryan's content (`Item.ident` is readable English that IS the
  subject up to 48 characters).
* **214's reason:** the ended-trigger reflection is handed the conversation it
  reflects on, which is his words verbatim.

**The trap is that a later reader would be RIGHT on today's content.** The
flag's own docstring invites a submitter that knows its directive is
machine-composed to say so and get the text, and before 213 the remark frame
*was* wholly machine-composed. 213 and 214 each make that reasoning unsound in a
different file from the flag — the counter-whose-meaning-changes-under-a-fixed-
name shape, applied to a privacy flag.

The one file that sets it true is `test_promise_without_call_record.py`, which
parametrises over it so both branches of `rows.py:678` are driven. That is the
opposite of a crossing: it is the only reason anyone knows the True branch
works. The pin sweeps the PACKAGES and so does not reach it, and a second arm
asserts that file is still the only one, so the exemption cannot quietly become
a population.

## 9. Open terms

1. **The after-census is gx10-1's** and is not in this file: the central regex
   share over spoken remarks against its voice control, the new `subject_chars`,
   and the share SPLIT by whether a voice or web turn of his preceded the remark
   within 30 and 60 minutes. Before the landing the two conditions are
   indistinguishable (27.9 against 25.0 percent at n 43 and 44; 28.8 against
   21.4 at n 59 and 28) — the signature of a path the subject never reaches.
2. **`agenda_collect.added` has never been read.** The query that explains both
   lifecycle zeros exists and has been writing since the job landed. Named here
   so it is not re-derived.
3. **`spool`'s SQL-only writer** is declared and invisible to any AST walk.
   Named so the one-way pin is not "tightened" into a two-way one.
