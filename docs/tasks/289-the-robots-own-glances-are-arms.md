# 289: the robot's own glances are arms, not durable questions

**Serves `docs/architecture/personality.md` section 11 (curiosity) and 6.2.** Box: **gx10-2** (code; gx10-1 publishes at its next gated restart). Results: `docs/results/289-the-robots-own-glances-are-arms.md`. Receipt by the classifier, mode as it falls, the reason line quoted in results. Author: the planning session, 2026-10-26 03:22Z, from results 284's 5.1 part (gx10-2). Order on gx10-2: after 287 and 247. Third person.

## Why

Results 284's 5.1 part: `residents.ARM_PREFIXES` does not hold `view.`, and `curiosity.is_arm(key)` is `body.startswith(ARM_PREFIXES)`, which `decay_curiosities` uses to put a row in the REFLECTIVE budget or the DURABLE one. So the 25 `view.object` rows and the 7 `view.activity` rows have been counted against the durable cap beside the questions Ryan asks. The planning session rules on the architecture: a curiosity the robot raised from its own glance (`view.*`) is an ARM, the same class as the other things it notices and lets go of; the durable budget is for what it is asked and what it keeps on purpose. A glance that crowds out his question is the wrong way round.

## Steps

1. Every reader of `is_arm` and `ARM_PREFIXES`, found by AST (sites by AST, values by import), listed in results with which branch each drives: the two budgets in `decay_curiosities`, any decay rate, any console grouping, any renderer. The brief names none as safe; each is read.
2. `view.` joins `ARM_PREFIXES` (one owner, imported everywhere it is needed). A test REPRODUCES THE DEFECT ON THE PRE-FIX CODE: a `view.object` row seeded through the writer lands in the durable bucket before and the reflective bucket after; a `curiosity.<slug>` row written by `mind.residents` stays durable in both. Each site from step 1 whose branch changes has an arm driving it.
3. The live rows: the planning session asks for a count by prefix of what sits in each budget at the fix (a census with its query), nothing deleted or moved; the decay runs on them as it would on any arm from the next tick.
4. Results: the site list, the before/after census, the section-11 row.

Constraints: no store on this box; the census is gx10-1's line at publish; report once at DONE in the fixed shape.
