#!/usr/bin/env python3
"""Generate the task 05 TTS text set: 25 neutral + 15 emotive items.

Python standard library only. Deterministic: seed 20260905. Re-running it
rewrites an identical `manifest.tsv`.

    python3 bench/05/text/make_text.py [--out bench/05/text/manifest.tsv]
    python3 bench/05/text/make_text.py --check     # regenerate to a temp file
                                                   # and diff against the committed one

What is generated and what is not
---------------------------------
The *sentences are hand-written*, below, in the register of the robot's spoken
replies -- they are not assembled from word lists, because the point of the set
is that Ryan can listen to forty items and hear a voice, not a word salad. The
seed only *selects* from the hand-written pools and *permutes* the order, so
the set is reproducible without being random-sounding.

The tags
--------
The inline tags are the ones the current Fish s2-pro voice in RRRobot actually
receives: square brackets, lower case, free text, no colon, prepended to the
clause with a single space or dropped inline mid-sentence. They are NOT the
`(joyful)`-style parenthesised markers -- that syntax does not exist in
RRRobot. See `bench/05/text/README.md` for the vocabulary with its source
lines.

Columns of `manifest.tsv`
-------------------------
  id           01..40, zero padded. 01-25 neutral, 26-40 emotive.
  slug         lower-case, hyphenated, unique; the listening file is
               `bench/05/listen/<engine>/<id>-<slug>.wav`.
  kind         neutral | emotive
  tags         the tag *names* used, comma separated, without the brackets
               ("super happy,laughing"). Empty for neutral.
  text_tagged  what a tag-aware engine is sent, tags included.
  text_plain   the same text with every `[...]` removed and whitespace
               collapsed -- what a tag-blind engine is sent, and the WER
               reference. The strip regex is RRRobot's own
               (`brain/reachyd/providers/cortex_resident.py:42`).
  words        word count of `text_plain`.

Coverage the brief asks for, asserted at the end of `build()`: joy, sadness,
surprise, a whisper, a laugh, a sigh, a mid-sentence pause and an excited
question each appear at least once, every tag name in the emotive set is used
at least once, and several items carry two tags.
"""

import argparse
import os
import random
import re
import sys
import tempfile

SEED = 20260905
TAG_RE = re.compile(r"\[[^\]]*\]")      # RRRobot cortex_resident.py:42


# --------------------------------------------------------------------------
# 25 neutral items, in the register of the robot's spoken replies.
# Four sub-kinds; the quota next to each is how many of the 25 come from it.
# Every sentence is hand-written and between 5 and 60 words.
# --------------------------------------------------------------------------

NEUTRAL = {
    # (quota, [sentences])
    "ack": (8, [
        "Got it, I'm on my way.",
        "Okay, moving to the left side of the room.",
        "Sure, I'll wait here until you get back.",
        "Done. The battery is back on the charger.",
        "I hear you. Give me a second.",
        "Yes, I can see the workbench from here.",
        "All right, I am stopping now.",
        "No problem, take your time.",
        "That one is charging, so I left it alone.",
        "Understood. I'll keep the camera pointed at the door.",
        "I am not sure I heard that correctly over the fan.",
        "Your keys are still on the bench where you set them down.",
        "I stopped recording when you left, and started again when you came back.",
    ]),
    "answer": (8, [
        "The front left leg is reporting a slightly higher current than the "
        "others, but it is still inside the normal band.",
        "Right now the room is twenty one degrees, and the fan on the compute "
        "box has not come on yet.",
        "I last saw your coffee cup on the shelf beside the monitor, about ten "
        "minutes ago.",
        "The map is a little stale on that side, so I would rather walk it "
        "again before I answer.",
        "There are three people in the room, and only one of them is facing me.",
        "I can reach the top shelf if I stand on the ramp, but I would rather "
        "not carry anything while I do it.",
        "The charger is plugged in, the light is green, and the last full cycle "
        "finished about an hour ago.",
        "That is the third time the door opened tonight, and each time it was "
        "the cat.",
        "I can do that, but it will take me a minute to turn around in this "
        "corner.",
        "The file finished copying while you were out, and nothing in the log "
        "looks unusual.",
        "I can hear you fine from across the room as long as nobody is running "
        "water. The sink is louder than a conversation, and my microphone does "
        "not know the difference.",
    ]),
    "question": (4, [
        "Do you want me to follow you, or wait here and keep watch?",
        "Should I pick the near one, or the one behind it?",
        "Which of those two is the one you meant?",
        "Do you want the short answer, or the whole thing with the numbers?",
        "Before I move, is anyone standing behind me?",
        "Do you want me to say that again, more slowly?",
        "Is this a good time, or should I come back later?",
    ]),
    "explain": (5, [
        "The reason I stopped is that the floor sensor lost the edge of the "
        "mat, and I would rather not guess where the drop is. If you nudge the "
        "mat back into place, I can pick the path up again without a full "
        "rescan.",
        "I keep two maps: a rough one that updates every few seconds, and a "
        "careful one that only updates when I stand still. When you ask me "
        "where something is, I answer from the careful one, which is why I "
        "sometimes pause before I reply.",
        "My hearing works better when the fan is off, because the fan sits "
        "right under the microphone and it fills the low end. If you hear me "
        "asking you to repeat things all evening, that is usually the reason, "
        "and closing the lid helps more than shouting.",
        "The battery reads about two thirds, which on this pack is roughly "
        "forty minutes of walking or three hours of sitting still and "
        "listening. I would rather come back to the charger before it gets low "
        "enough that the legs start to feel slow.",
        "I did not move because the path I wanted crosses the cable run, and I "
        "have caught a foot on that before. Give me a moment and I will take "
        "the long way around the table instead.",
        "The short version is that the left rear leg calibrates about two "
        "millimetres low, so every time I plant it the body leans a little. It "
        "is small enough that walking hides it, and obvious the moment I try to "
        "stand perfectly still.",
    ]),
}


# --------------------------------------------------------------------------
# The emotive pool, grouped by the capability the brief names. One item is
# drawn from each of the eight named groups first, so each is guaranteed;
# the remaining seven are drawn from what is left of the whole pool.
# --------------------------------------------------------------------------

EMOTIVE = {
    "joy": [
        "[super happy] You're back! I kept the light on by the door for you.",
        "[happy] That worked on the first try, and I did not even have to look "
        "twice.",
        "[super happy] The whole loop ran clean, [laughing] which almost never "
        "happens on a Friday.",
    ],
    "sadness": [
        "[very sad] I dropped it. I had it balanced and then the leg gave out, "
        "and I am sorry.",
        "[sad] I waited by the door for most of the afternoon, and nobody came "
        "in.",
        "[sad] I could not finish the map, [sighs] and I will have to start "
        "that corner again tomorrow.",
    ],
    "surprise": [
        "[shocked] There is somebody standing right behind you!",
        "[surprised] Oh, that is much heavier than it looks.",
        "[shocked] It moved on its own, [long pause] and I have no idea what "
        "pushed it.",
    ],
    "whisper": [
        "[whisper] Don't wake him. I'll fold the legs down and stay where I am.",
        "[whisper] The cat is asleep under the bench, [in a tiny voice] and I "
        "would rather not be the one to move her.",
    ],
    "laugh": [
        "[laughing] You asked me that four times today, and I gave you a "
        "different answer every time.",
        "[happy] I walked straight into the chair again, [laughing] and I still "
        "cannot see it on the map.",
    ],
    "sigh": [
        "[sighs] All right, I will run the whole calibration again from the top.",
        "[sighs] The fan came back on, [sad] so you are going to have to speak "
        "up for the rest of the evening.",
    ],
    "pause": [
        "I checked the shelf, the bench and the floor, [long pause] and your "
        "glasses are not in this room.",
        "[thoughtful] Give me a second, [long pause] I think the answer is "
        "behind the door.",
    ],
    "excited_question": [
        "[very excited] Are we going outside? I have not been past the door in "
        "days!",
        "[excited] Wait, is that the new leg? [very curious] Can I try it now?",
    ],
    "other": [
        "[very curious] What is that noise coming from under the table?",
        "[thoughtful] I think I have seen that before, but I cannot place "
        "where.",
        "[very confused] You said left, and then you pointed right, and now I "
        "am not sure which one you meant.",
        "[calm] I am going to hold still for a moment while the map settles.",
        "[very affectionate] I like it when you sit down here to work. It is "
        "the only time I get to watch something happen slowly.",
        "[sleepy] I am going to go quiet for a while, [long pause] but I will "
        "still be listening.",
        "[angry] I have asked twice now, and the door is still blocked.",
    ],
}

REQUIRED_GROUPS = ["joy", "sadness", "surprise", "whisper", "laugh", "sigh",
                   "pause", "excited_question"]

N_NEUTRAL = 25
N_EMOTIVE = 15


def strip_tags(text):
    return re.sub(r"\s+", " ", TAG_RE.sub(" ", text)).strip()


def tag_names(text):
    return [t[1:-1].strip() for t in TAG_RE.findall(text)]


def slugify(text, used):
    words = re.sub(r"[^a-z0-9 ]+", "", strip_tags(text).lower()).split()
    base = "-".join(words[:4]) or "item"
    slug, n = base, 1
    while slug in used:
        n += 1
        slug = "%s-%d" % (base, n)
    used.add(slug)
    return slug


def build():
    rng = random.Random(SEED)

    # --- neutral: quota per sub-kind, then one permutation of the 25 ---
    neutral = []
    for name in sorted(NEUTRAL):
        quota, pool = NEUTRAL[name]
        neutral.extend(rng.sample(pool, quota))
    rng.shuffle(neutral)
    assert len(neutral) == N_NEUTRAL, len(neutral)

    # --- emotive: one per required group, then fill from what is left ---
    emotive, taken = [], set()
    for group in REQUIRED_GROUPS:
        pick = rng.choice(EMOTIVE[group])
        emotive.append(pick)
        taken.add(pick)
    rest = [s for g in sorted(EMOTIVE) for s in EMOTIVE[g] if s not in taken]
    emotive.extend(rng.sample(rest, N_EMOTIVE - len(emotive)))
    rng.shuffle(emotive)
    assert len(emotive) == N_EMOTIVE, len(emotive)

    rows, used = [], set()
    for text in neutral + emotive:
        kind = "emotive" if TAG_RE.search(text) else "neutral"
        plain = strip_tags(text)
        rows.append({
            "id": "%02d" % (len(rows) + 1),
            "slug": slugify(text, used),
            "kind": kind,
            "tags": ",".join(tag_names(text)),
            "text_tagged": text,
            "text_plain": plain,
            "words": str(len(plain.split())),
        })

    check(rows)
    return rows


def check(rows):
    """Everything the brief asks the set to contain."""
    neutral = [r for r in rows if r["kind"] == "neutral"]
    emotive = [r for r in rows if r["kind"] == "emotive"]
    assert len(rows) == 40, len(rows)
    assert len(neutral) == N_NEUTRAL and len(emotive) == N_EMOTIVE
    assert len({r["slug"] for r in rows}) == 40, "slugs are not unique"
    for r in rows:
        n = int(r["words"])
        assert 5 <= n <= 60, (r["id"], n, r["text_plain"])
        assert not TAG_RE.search(r["text_plain"]), r["id"]
        assert (r["tags"] != "") == (r["kind"] == "emotive"), r["id"]
    lens = sorted(int(r["words"]) for r in neutral)
    assert lens[0] <= 8 and lens[-1] >= 40, ("neutral length spread", lens)

    used = set()
    for r in emotive:
        used.update(r["tags"].split(","))
    # the eight capabilities the brief names, by the tag that carries each
    need = {"joy": ("super happy", "happy"), "sadness": ("very sad", "sad"),
            "surprise": ("shocked", "surprised"), "whisper": ("whisper",),
            "laugh": ("laughing",), "sigh": ("sighs",),
            "pause": ("long pause",),
            "excited": ("very excited", "excited")}
    for cap, tags in need.items():
        assert used.intersection(tags), "no emotive item covers %s" % cap
    # an excited *question*
    assert any(r["text_plain"].rstrip().endswith("?")
               and ("very excited" in r["tags"] or "excited" in r["tags"])
               for r in emotive), "no excited question"
    # at least one tag placed mid-sentence, not only at the head of the clause
    assert any(TAG_RE.search(r["text_tagged"], 1) for r in emotive
               if r["text_tagged"].count("[") >= 2), "no mid-sentence tag"
    assert sum(1 for r in emotive if "," in r["tags"]) >= 3, "too few two-tag items"


COLUMNS = ["id", "slug", "kind", "tags", "text_tagged", "text_plain", "words"]


def write(rows, path):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\t".join(COLUMNS) + "\n")
        for r in rows:
            for c in COLUMNS:
                assert "\t" not in r[c] and "\n" not in r[c], (r["id"], c)
            fh.write("\t".join(r[c] for c in COLUMNS) + "\n")


def main(argv=None):
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=os.path.join(here, "manifest.tsv"))
    ap.add_argument("--check", action="store_true",
                    help="regenerate and compare against --out, write nothing")
    args = ap.parse_args(argv)

    rows = build()
    if args.check:
        tmp = tempfile.NamedTemporaryFile("w", delete=False, suffix=".tsv")
        tmp.close()
        write(rows, tmp.name)
        same = (open(tmp.name, encoding="utf-8").read()
                == open(args.out, encoding="utf-8").read())
        os.unlink(tmp.name)
        sys.stdout.write("%s: %s\n" % (args.out, "identical" if same else "DIFFERS"))
        return 0 if same else 1

    write(rows, args.out)
    n = [int(r["words"]) for r in rows]
    ne = [int(r["words"]) for r in rows if r["kind"] == "neutral"]
    em = [int(r["words"]) for r in rows if r["kind"] == "emotive"]
    tags = {}
    for r in rows:
        for t in filter(None, r["tags"].split(",")):
            tags[t] = tags.get(t, 0) + 1
    sys.stdout.write(
        "wrote %s: %d items, %d words total\n"
        "  neutral %d  words min/median/max %d/%d/%d\n"
        "  emotive %d  words min/median/max %d/%d/%d  (%d with two tags)\n"
        "  tags used: %s\n"
        % (args.out, len(rows), sum(n),
           len(ne), min(ne), sorted(ne)[len(ne) // 2], max(ne),
           len(em), min(em), sorted(em)[len(em) // 2], max(em),
           sum(1 for r in rows if "," in r["tags"]),
           ", ".join("%s x%d" % (k, v) for k, v in sorted(tags.items()))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
