# 297: a phantom "Thank you" at the start of his replies since Granite

**Serves `docs/architecture/personality.md` section 2.5 (Hearing).** Boxes: **gx10-1** reads (step 1; the rows and the clips' marks are here); **gx10-2** fixes (step 2; the gateway's second pass is its code); gx10-1 publishes. Results: `docs/results/297-a-phantom-thank-you-since-granite.md` (each box appends). Receipt by the classifier, mode as it falls, the reason line quoted in results. Author: the planning session, 2026-10-29 03:58Z, on Ryan's report (his own session, verbatim: "Since changing speech to Granite, it often hears a phatom \"Thank you\" at the start of my responses when I reply to the robot. I'm not sure if something is getting clipped at the wrong spot or there might be some other bug."). Order: gx10-1 after 296 step 1, before 283; gx10-2 after 296 step 2. Third person.

## Why

Granite Speech became the live second pass at 2026-10-26 05:15Z (285). The second pass re-reads the whole captured utterance (`gateway_voice/second_pass.py`, the `pcm` the streaming pass heard) and its text replaces the streaming text when it answers inside the deadline. A leading "Thank you" that the streaming pass did not hear is the known shape of an autoregressive speech model given leading non-speech audio (silence, the tail of the robot's own voice through the mic, a breath): it writes the most common opening of its training data. Two things are measurable: does the clip's head hold non-speech or the robot's tail (the clip boundary question he raises), and does the streaming pass's text begin where Granite's does.

## Step 1 (gx10-1): the rows

Over his turns since 2026-10-26 05:15Z (`source IN ('voice','web')`, bench sessions excluded): the second-pass rows whose text begins with a phrase absent from the streaming text's head (`stt_source` rows with `differs`, the texts read by key name), counted, against the same window before the swap as the control (Parakeet second pass). For those turns: the clip's leading silence or energy profile if a mark records it (onset marks, `turn_cut`), the gap from the robot's last audible frame to the clip start, and whether the clip began while the robot was still speaking. One table: n turns, n with a phantom head, the phantom phrases by count, the head gap distribution.

## Step 2 (gx10-2): the fix

From the reading, in this order of preference: (a) if the clip head holds the robot's tail or long non-speech, the clip sent to the second pass starts at the streaming pass's first speech onset (the VAD mark the gateway already has), not at capture start; (b) a head guard: when the second pass's first words are absent from the streaming text's first words and the streaming pass heard speech there, the second pass's head is dropped to the first aligned word, with the row saying `head_dropped` and the dropped text's length; never a word list. Both tested on clips built from the rows' shapes (a bench clip with a silent head drives (a); a fixture with disagreeing heads drives (b)); the fail-open contract unchanged.

## Step 3 (gx10-1): publish and read

The gated restart; the next day's phantom-head count against step 1's, same query; his word.

Constraints: the STT key never printed; `-m "not live"`; bench clips on bench sessions; report once at DONE in the fixed shape.
