# Part C → Part D: how to wire recall into the assembler

Part C owns `brain/src/brain/context/recall.py` and
`brain/src/brain/gateway/embed.py`. **It has not edited
`brain/context/assembly.py` or `brain/context/blocks.py`** — those are Part D's
this task. Nothing in the assembler has to change: `ContextAssembler.build`
already takes `recall=""` and already has a `recall` tail slot. What follows is
the two-line call site and the four things worth knowing about it.

## The call site

```python
from brain.context.recall import recall_for_turn, render_recall_block

# In the assembler path, after the user's text is known and before build():
result = await recall_for_turn(store, user_text, deadline_s=0.4, gateway=gateway)
built = assembler.build(user_text, recall=result.block, speaker=..., ...)
```

`result.block` is already the rendered block. `render_recall_block(hits)` is
exported for a caller that wants to render a set of hits it got some other way
(a test, the console); the normal path never needs it, because `recall_for_turn`
has already called it.

## Four things about that block

1. **It is a string or it is empty.** Empty store, query under 24 characters,
   a blown deadline with nothing in hand, a dead embedder, a broken FTS index —
   every one of them returns `""`. `blocks.render_tail` drops empty slots, so
   the tail is unchanged when there is nothing to recall. There is no "no
   memories found" line, on purpose.
2. **It never raises.** `docs/rules/brain-core.md` section 11: "Recall is
   garnish; never raises; failure → empty block." Do not wrap the call in a
   `try`; if you feel the need to, that is a bug in `recall.py` and it should
   be fixed there.
3. **It is already budgeted.** The block is capped at 160 tokens
   (`recall.BLOCK_TOKENS`) and each snippet at 420 chars
   (`recall.SNIPPET_CHARS`, the rules doc's verbatim cap). The 160 is a third
   of the 500-token tail and is re-derived from the rules' "1,600 chars total"
   in tokens, as that rule's port note asks. `fit_tail` is still the backstop —
   the recall slot is unprotected and is the second thing the tail trims, after
   the prelude — but under normal traffic it will not be reached.
4. **It carries hostile text.** Everything in it came out of the store, which
   means it came out of a microphone. Snippets are whitespace-collapsed,
   stripped of the block's own delimiters, of a leading `#`, and of a
   `system:`/`assistant:` prefix, and the block opens with a line telling the
   model it is reading records and not instructions. Please keep the block as
   one slot in the *user* message; putting retrieved text into the system
   message would undo all of that.

## Where it goes in the tail

`docs/rules/brain-core.md` section 8, "Dynamic prefix order": prelude → live →
recall, then the user message. The slot list in `build` already has that order
(`prelude`, `now`, `recall`, `user`, `system_context`) and Part C has not moved
it. If Part D moves the prelude into the stable prefix, recall becomes the
first unprotected slot in the tail and therefore the first thing trimmed — that
is the right order and matches the rule ("recall is garnish").

## The write side, which is not the assembler's

An `embeddings` row is written **after** its source row, per
`docs/contracts/store.md` rule 6. The store's view hook does **not** fit: its
signature is `(table, key)` and `key` is `None` for append tables, so a hook
cannot know which row was just written. So it is an explicit call, and whoever
owns the persist path (Part B / the turn engine) makes it:

```python
from brain.context.recall import embed_turn

turn_id = store.append("turns", {...}, writer=...)     # already there
await embed_turn(store, gateway, turn_id, text)        # the new line, after it
```

`embed_turn` reads the source row back before writing the vector and raises
`RecallOrderError` if it is not there — the one function in `recall.py` that
raises, because a dangling `source_id` in a table with no foreign key is
invisible for months. A crash between the two lines loses a vector, not a
memory: the turn is durable and a re-embed job can find rows with no
`embeddings` row.

## What Part C measured, so nobody re-measures it

`bench/11/partC/recall-timing.txt`: end-to-end recall p95 **7.3 ms** on the
store as it is and **59.6 ms** at 50,000 rows, against a 400 ms budget. The
embed is ~6 ms of that in both; the rest is the two store legs. Recall is not
where the tail's latency is.
