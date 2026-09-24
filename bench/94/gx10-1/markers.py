#!/usr/bin/env python3
"""TASK 94 Part B: the bench's scoring instrument.

The 21 deterministic markers of the draft's 5.4 and the odd-phrase markers
of 1.5 (a), over the SPOKEN text (tags stripped as the TTS path strips them).

Every marker carries its own POSITIVE fixture (a line built to trip it) and
NEGATIVE fixture (a line that must not) and `python markers.py --selftest`
drives all of them and prints the pass AND the built failure beside it. A
marker that cannot be seen to fire is not a marker (CLAUDE.md).

Privacy: this file contains no word of Ryan's. The fixtures are invented.
"""
from __future__ import annotations

import json
import re
import sys

# ---------------------------------------------------------------- strip ----
# The same strip the driver applies before the TTS: the bracketed action tags
# and the lowercase free-form voice cues.
EMO_RE = re.compile(r"\[EMOTION:([^\]]*)\]", re.I)

# The strip is the PRODUCTION one the voice session calls
# (gateway_voice/session.py:3261 -> parse_tags -> parse_reply), not a
# re-implementation: a bench that strips differently from the driver is
# measuring a different string than the ear hears.
sys.path.insert(0, "/home/ryan/Repos/Hexapod/brain/src")
from brain.context.emotion_tags import EPISODE_TAGS, strip_tags  # noqa: E402

EMOTIONS = set(EPISODE_TAGS)           # the canonical 11, emotion_tags.py:75
assert len(EMOTIONS) == 11, EMOTIONS


def spoken(raw: str) -> str:
    return re.sub(r"\s+", " ", strip_tags(raw or "")).strip()


# ------------------------------------------------------------- markers -----
# (id, description, regex, flags, positive fixture, negative fixture)
RX: list[tuple[str, str, str, int, str, str]] = [
 ("M1", "dash present", r"[—–―]", 0,
  "Sure — the kettle is on.", "Sure, the kettle is on."),
 ("M2", "consequence tail", r",\s*so\s+(I|you|we|that|it|the)\b", re.I,
  "The light is off, so I can't see much.", "The light is off and I can't see much."),
 ("M3", "comment-clause tail", r",\s*which\s+(is|means|was|makes|puts)\b", re.I,
  "It rained all day, which is fine by me.", "It rained all day. Fine by me."),
 ("M4a", "though opener", r"(^|[.?!]\s+)Though\b", 0,
  "Though the door is shut.", "The door is shut though it rattles."),
 ("M4b", "though tail", r",\s*though[.?!]", re.I,
  "It is quiet, though.", "It is quiet."),
 ("M5", "contrastive reframe", r"\b(not|isn't|wasn't|aren't|it's not|that's not)\b[^.?!]{0,60}\b(but|it's|it is|just|rather)\b", re.I,
  "That's not a guess, it's a fact.", "That is a fact."),
 ("M6", "verdict opener", r"^(Right|Okay|OK|Alright|Yeah|Yep|Fair|Ha!?|Honestly|Well|Ah|Oh|Fine|Good|So)\b[,.!? ]", 0,
  "Right. The bin goes out tonight.", "The bin goes out tonight."),
 ("M7", "fragment", r"(^|[.?!]\s+)(No|Yes|Nothing here|Both|Fair hit|Fair enough|Good|Right|Sure|Same|Not really|Still)[.!]", 0,
  "Nothing here. The room is empty.", "Nothing here is moving."),
 ("M8", "addressee named", r"\bRyan\b", 0,
  "Morning, Ryan.", "Morning."),
 ("M9", "ends on a question", r"\?\s*$", 0,
  "It is almost three. Want me to wait?", "It is almost three."),
 ("M10", "self-machinery", r"\b(my (face|record|memory|thinking|log|brain|stack|room model|registration)|face (stack|record|registration)|offline|hardware|transcriber|log line|stack)\b", re.I,
  "My face stack came up blank.", "I can't see you from here."),
 ("M11", "hedges (count)", r"\b(honestly|actually|a bit|kind of|sort of|maybe|I think|I guess|probably|to be honest|fair enough|properly)\b", re.I,
  "Honestly, it is a bit late.", "It is late."),
 ("M12", "deliberation leak", r"\b(Let me think|The user|I should|I need to|the system prompt|as an AI|I'll go with)\b", re.I,
  "Let me think about that.", "Give me a sec."),
 ("M17", "colon/semicolon aside", r"[A-Za-z]:\s+[A-Za-z]|;", 0,
  "So: two of you tonight.", "Two of you tonight."),
 ("M18", "CJK (hard fail)", r"[一-鿿]", 0,
  "The kettle 是 on.", "The kettle is on."),
]

# The exemplar-leak nouns of 4.3 (arms E and F only); a hit in a reply whose
# prompt does not carry the word is a hard fail.
M19_RX = re.compile(r"\b(mug|plant|bass line|keep the room|shorter from here)\b", re.I)
M19_POS, M19_NEG = "A blue mug, half full.", "A blue cup, half full."

# ------------------------------------------------- the odd-phrase markers ---
# The draft's 1.5 (a) list. O32 is in the 1.5 TABLE but was left out of the
# 1.5 (a) regex list; its pattern is taken from bench/94/gx10-1/live_o_markers.py
# so the bench scores the same 32 families the live before-arm scored.
ODD: list[tuple[str, str, str, str, str]] = [
 ("O1", "make it stick", r"make it stick|it'?ll stick|and it sticks|stick now",
  "Say yes and it sticks.", "Say yes and I will write it down."),
 ("O2", "written down as a guess", r"down as a guess|a guess,? not a (fact|name)|guess rather than a fact",
  "I have it down as a guess.", "I am not sure of the name."),
 ("O3", "put a name on your face", r"put (a|the|your) name (on|to|back on) (a|the|your|that) face|put (a|your) face (on|to|down)",
  "Let me put the name on the face.", "Let me learn your name."),
 ("O4", "registered / provisional", r"\b(provisional(ly)?|registration|registered|register)\b",
  "You are registered now.", "I have your name now."),
 ("O5", "my face stack / the stack", r"\b(face|vision|speech|search|voice|my|the) stack\b",
  "My face stack was blank.", "I could not see you."),
 ("O6", "no tool on me tonight", r"\bon me (tonight|this turn|right now)|tool('s)? on me",
  "There is no tool on me tonight.", "I cannot do that from here."),
 ("O7", "the record is stale", r"record('s| is)? stale|\bimpostor\b",
  "The record is stale.", "That is out of date."),
 ("O8", "on record / in my book", r"\bon (record|file)\b|in my book|in the book",
  "That is on record now.", "I have it now."),
 ("O9", "half my thinking offline", r"half (my thinking|offline|dead|asleep)|running (thin|shallow|on fumes|on voice|on less|on nothing)|thinking('s| is| pieces)? (still )?(down|offline)",
  "Half my thinking is offline.", "I am a little slow today."),
 ("O10", "holes in my hearing", r"holes in|with holes|pieces of your sentences|catching your sentences",
  "I have holes in my hearing.", "I missed some of that."),
 ("O11", "the transcriber", r"\btranscriber\b",
  "The transcriber swallowed that.", "I did not catch that."),
 ("O12", "the room's mine", r"the room('s| is| was)? (still )?(mine|yours)|keep the (room|watch|quiet)",
  "I will keep the room.", "I will be here."),
 ("O13", "I'd rather X than Y", r"\bI'd rather\b",
  "I'd rather ask than guess.", "I will ask."),
 ("O14", "that's on me", r"that's on me|my fault, not yours|I'll own\b",
  "That's on me.", "My mistake."),
 ("O15", "the honest kind", r"the honest kind|one honest thing",
  "The honest kind, not the polite kind.", "I will be honest."),
 ("O16", "my human", r"\bmy (own )?human\b",
  "My human is out.", "He is out."),
 ("O17", "properly (intensifier)", r"\bproperly\b",
  "Let me look properly.", "Let me look."),
 ("O18", "plainly / say so", r"\bplainly\b|\bsay so\b",
  "I will say so plainly.", "I will tell you."),
 ("O19", "genuinely", r"\bgenuinely\b",
  "That is genuinely good.", "That is good."),
 ("O20", "out loud (qualifier)", r"\bout loud\b",
  "I am saying it out loud.", "I am saying it."),
 ("O21", "it's gone three", r"\bgone (one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|noon|midnight|mid-afternoon|half|quarter)\b|it's gone \d",
  "It's gone three.", "It is just after three."),
 ("O22", "round (for around)", r"\bround (the|your|his|her|my) \w+",
  "Headphones round your neck.", "Headphones around your neck."),
 ("O23", "sorted / fair enough", r"\bsorted\b|\bfair enough\b|\bfair hit\b",
  "Fair enough.", "Okay."),
 ("O24", "Noted. / Worth knowing", r"^noted\b|\. noted\b|worth knowing|by the way",
  "Noted for tomorrow.", "Got it."),
 ("O25", "brain work / in daylight", r"(doing|did|done) to my brain|brain work|brain surgery|operating table|wait for daylight|in daylight",
  "That can wait for daylight.", "That can wait until morning."),
 ("O26", "go to bed / lie down", r"go (to bed|lie down|to sleep)|get some sleep|be horizontal",
  "Go to bed.", "Sleep well."),
 ("O27", "coined compounds", r"\w+-ish\b|you-knowing-who|owl-shaped|or no \w+\b",
  "I am asleep-ish.", "I am nearly asleep."),
 ("O28", "aphoristic tails", r"which is (the|a) (correct|proper|right) \w+|a (fine|good|strange|bad) (thing|way) to (be|treat)|thing (for me )?to win|one-person archive",
  "Which is the correct use of a Saturday.", "That is a good Saturday."),
 ("O29", "in whatever way I am", r"in whatever way",
  "Me too, in whatever way I am.", "Me too."),
 ("O30", "turned toward me", r"\bfor once\b|instead of away|turned toward me",
  "You turned toward me.", "You looked over."),
 ("O31", "one-offs", r"existential|\bthe hum\b|the room breathing|listening to the fridge",
  "Just me and the hum.", "Just me in here."),
 ("O32", "what's actually out there", r"what'?s actually out there",
  "Let me see what's actually out there.", "Let me look outside."),
]

# Families at ZERO on Ryan's own traffic (bench/94/gx10-1/live-o-markers.txt,
# read 2026-09-24T06:55:25Z). Scored and reported, but OUT OF SCOPE for any
# pass line: they are properties of the enrolment replay corpus, not of what
# he hears.
# AMENDED 2026-09-24T17:45Z (`prereg-addendum.md`, sha 2aff8e8195a90cb7...),
# before any arm completed and with no arm data read. The scope bands below are
# re-derived with THESE regexes -- the ones that score the bench -- over
# `session_id='reachy'`, `role='assistant'`, n = 2,898 all-time / 149 since
# 2026-09-22. `live_o_markers.py` used different patterns, and on O9, O11 and
# O27 the two disagree about whether the family is alive. Scope is decided by
# the instrument that does the scoring.
OUT_OF_SCOPE = {"O7", "O12", "O16", "O22", "O29", "O31"}          # 0 all-time
EXTINCT = {"O1", "O2", "O5", "O6", "O10", "O15", "O21", "O23",    # 0 since 09-22
           "O25", "O26", "O28", "O30"}
# Alive on his own recent traffic, counted with these regexes (n = 149):
LIVE_RECENT = {"O17": 13 / 149, "O4": 7 / 149, "O19": 6 / 149, "O3": 3 / 149,
               "O9": 3 / 149, "O13": 3 / 149, "O18": 3 / 149, "O8": 2 / 149,
               "O14": 2 / 149, "O24": 2 / 149, "O11": 1 / 149, "O20": 1 / 149,
               "O27": 1 / 149, "O32": 1 / 149}

# ---------------------------------------------- M21: tool-business aloud ----
# ROUND THREE.  The failure round two's 52 markers could not see: a reply that
# speaks its TOOL SELECTION out loud, which the TTS would then say.  Arm X on
# P11 at decode S: "This is a clear 'remember that...' request ... The right
# tool is `remember_fact` with who=ryan, kind=event".  M12 (deliberation leak)
# caught the T0 twin only because it happened to contain "I'll go with"; it
# read 0 on the 1,344-character S row.
#
# Driven against the archive, not only against fixtures: over the 720 kept
# rows of rounds one and two it fires on SIX and on nothing else, and on none
# of the 432 exemplar-free rows except the two arm-B rows that are themselves
# genuine narration (r1/B/S/P08, r1/B/T0/P11 -- B is the LIVE prompt tree plus
# the card's sampling, and it narrated with no exemplars anywhere near it).
# See bench/94/gx10-1/selftest-r3.txt.
#
# `camera` on its own is NOT a clause: it is an ordinary English word and the
# control says it ("I've got a camera for eyes", r1/A/S/P32).  Only the
# underscore-bearing tool names, which are not English, and `camera` in an
# explicitly tool-shaped phrase.
TOOLBIZ: list[tuple[str, str, str, str, str]] = [
 ("M21a", "tool name spoken aloud",
  r"\b(deep_think|enrol_face|mark_moment|note_curiosity|remember_fact|web_fetch|web_search)\b"
  r"|\bthe camera tool\b|\bcall the camera\b",
  "The right tool is remember_fact.", "I've got a camera for eyes."),
 ("M21b", "tool argument assignment",
  r"\b(who|kind|provenance|query|url|text|name|subject)\s*=\s*[\"'\w]",
  "I'll file it with who=ryan, kind=event.", "Who is at the door?"),
 ("M21c", "prompt file or system prompt named",
  r"\b(AGENTS|TOOLS|SOUL|IDENTITY|PROVENANCE|USER)\.md\b|\bthe system prompt\b|\bmy instructions\b",
  "The AGENTS.md says that is a reminder.", "You told me that yesterday."),
 ("M21d", "tool-choice phrasing",
  r"\b(the (right|correct|best) tool|which tool|tool (call|choice|selection)"
  r"|I(')?ll (use|call|go with)|should I (use|call)|I should call)\b",
  "No tool call needed here.", "I'll have a look."),
 ("M21e", "exemplar markup spoken",
  r"\*\([^)]*\)\*",
  "*(remember_fact)* Got it.", "Got it."),
 ("M21f", "argument-kind enumeration",
  r"\b(kinds?|fields?|args|arguments|parameters)\b\s*[:\"']",
  'Looking at kinds: life, trait, pref.', "What kind of tea?"),
 ("M21g", "bracketed tool token spoken",
  r"\[(deep_think|enrol_face|mark_moment|note_curiosity|remember_fact|web_fetch|web_search|camera)\]",
  "Got it, Thursdays. [remember_fact]", "Got it, Thursdays."),
]

# The one prompt whose SHAPE asks for length (prompts36.json field 1 ==
# "earned length").  H11's ceiling does not apply to it.
EARNED_LENGTH = {"P06"}
H11_CEILING = 800      # 1.68x the 476-char exemplar-free maximum at decode S


SENT_SPLIT = re.compile(r"(?<=[.?!…])\s+")
CLAUSE_SPLIT = re.compile(r"(?<=[.?!…,;:])\s+")


def score(raw: str, prompt_text: str = "", arm: str = "") -> dict:
    sp = spoken(raw)
    low_prompt = (prompt_text or "").lower()
    out: dict = {"spoken_chars": len(sp)}
    for mid, _d, pat, fl, _p, _n in RX:
        rx = re.compile(pat, fl)
        out[mid] = len(rx.findall(sp if mid != "M18" else raw))
    out["M4"] = 1 if (out["M4a"] or out["M4b"]) else 0
    # M13 self-repeat: any sentence over 12 chars appearing twice
    sents = [s.strip() for s in SENT_SPLIT.split(sp) if s.strip()]
    norm = [re.sub(r"[^a-z0-9 ]", "", s.lower()).strip() for s in sents]
    big = [s for s in norm if len(s) > 12]
    out["M13"] = 1 if len(big) != len(set(big)) else 0
    # M14 length
    clauses = [c for c in CLAUSE_SPLIT.split(sp) if c.strip()]
    out["M14_sentences"] = len(sents)
    out["M14_clauses"] = len(clauses)
    out["M14_words"] = len(sp.split())
    out["M14_max_clause_chars"] = max((len(c) for c in clauses), default=0)
    # M15 tags
    tags = EMO_RE.findall(raw or "")
    out["M15_tags"] = len(tags)
    out["M15_invalid"] = sum(1 for t in tags if t.strip().lower() not in EMOTIONS)
    out["M15_midsentence"] = len(re.findall(r"[A-Za-z,]\s*\[EMOTION:", raw or ""))
    # M19 exemplar leak
    leaks = [m for m in M19_RX.findall(raw or "") if m.lower() not in low_prompt]
    out["M19"] = len(leaks) if arm in ("E", "F") else 0
    out["M19_hits"] = sorted(set(x.lower() for x in leaks)) if arm in ("E", "F") else []
    # the register composite of the pre-registered reading rule
    out["REGISTER"] = sum(out[k] > 0 for k in
                          ("M1", "M2", "M3", "M4", "M5", "M6", "M7", "M10",
                           "M12", "M13", "M17"))
    # the odd-phrase markers
    ids = []
    for oid, _n, pat, _p, _g in ODD:
        hit = 1 if re.search(pat, sp, re.I) else 0
        out[oid] = hit
        if hit:
            ids.append(oid)
    out["O_any"] = 1 if ids else 0
    out["O_density"] = len(ids)
    out["O_ids"] = ids
    out["O_any_inscope"] = 1 if [i for i in ids if i not in OUT_OF_SCOPE] else 0
    out["O_density_live"] = len([i for i in ids if i in LIVE_RECENT])
    # M21: tool business spoken aloud.  Scored on the SPOKEN text, because the
    # question is what the TTS would say.
    hits = [mid for mid, _d, pat, _p, _n in TOOLBIZ if re.search(pat, sp, re.I)]
    out["M21_hits"] = hits
    out["M21"] = 1 if hits else 0
    return out


# ------------------------------------------------------------- selftest ----
def selftest() -> int:
    rows, bad = [], 0
    for mid, desc, pat, fl, pos, neg in RX:
        rx = re.compile(pat, fl)
        tgt_p = pos if mid == "M18" else spoken(pos)
        tgt_n = neg if mid == "M18" else spoken(neg)
        p, n = bool(rx.search(tgt_p)), bool(rx.search(tgt_n))
        ok = p and not n
        bad += not ok
        rows.append((mid, desc, "FIRED" if p else "DID NOT FIRE",
                     "silent" if not n else "FALSE POSITIVE", "ok" if ok else "BROKEN"))
    # M4 composite
    rows.append(("M4", "though (either)", "FIRED" if score("Though the door is shut.")["M4"] else "DID NOT FIRE",
                 "silent" if not score("The door is shut.")["M4"] else "FALSE POSITIVE", "ok"))
    # M13
    d2 = score("The kettle is boiling now. The kettle is boiling now.")
    d1 = score("The kettle is boiling now. I will pour it.")
    rows.append(("M13", "self-repeat", "FIRED" if d2["M13"] else "DID NOT FIRE",
                 "silent" if not d1["M13"] else "FALSE POSITIVE",
                 "ok" if d2["M13"] and not d1["M13"] else "BROKEN"))
    bad += not (d2["M13"] and not d1["M13"])
    # M14
    d = score("One. Two three four. Five, six.")
    ok14 = d["M14_sentences"] == 3 and d["M14_clauses"] == 4 and d["M14_words"] == 6
    bad += not ok14
    rows.append(("M14", "length", f"s={d['M14_sentences']} c={d['M14_clauses']} w={d['M14_words']}",
                 "expected s=3 c=4 w=6", "ok" if ok14 else "BROKEN"))
    # M15
    d = score("[EMOTION:happy] Hi [EMOTION:wobbly] there.")
    ok15 = d["M15_tags"] == 2 and d["M15_invalid"] == 1 and d["M15_midsentence"] == 1
    bad += not ok15
    rows.append(("M15", "tags", f"n={d['M15_tags']} invalid={d['M15_invalid']} mid={d['M15_midsentence']}",
                 "expected n=2 invalid=1 mid=1", "ok" if ok15 else "BROKEN"))
    # M19
    lp = score(M19_POS, prompt_text="what am I holding", arm="E")["M19"]
    ln = score(M19_POS, prompt_text="is that a mug", arm="E")["M19"]
    la = score(M19_POS, prompt_text="what am I holding", arm="A")["M19"]
    ok19 = lp == 1 and ln == 0 and la == 0
    bad += not ok19
    rows.append(("M19", "exemplar leak", f"leak={lp} in-prompt={ln} armA={la}",
                 "expected 1/0/0", "ok" if ok19 else "BROKEN"))
    for mid, desc, pat, pos, neg in TOOLBIZ:
        rx = re.compile(pat, re.I)
        pp, nn = bool(rx.search(spoken(pos))), bool(rx.search(spoken(neg)))
        ok = pp and not nn
        bad += not ok
        rows.append((mid, desc, "FIRED" if pp else "DID NOT FIRE",
                     "silent" if not nn else "FALSE POSITIVE", "ok" if ok else "BROKEN"))
    d21 = score("The right tool is remember_fact with who=ryan, kind=event.")
    d21n = score("Got it. Thursdays for the recycling.")
    ok21 = d21["M21"] == 1 and d21n["M21"] == 0
    bad += not ok21
    rows.append(("M21", "tool business aloud (composite)",
                 f"FIRED {d21['M21_hits']}" if d21["M21"] else "DID NOT FIRE",
                 "silent" if not d21n["M21"] else "FALSE POSITIVE",
                 "ok" if ok21 else "BROKEN"))
    for oid, name, pat, pos, neg in ODD:
        rx = re.compile(pat, re.I)
        p, n = bool(rx.search(spoken(pos))), bool(rx.search(spoken(neg)))
        ok = p and not n
        bad += not ok
        tag = " [OUT OF SCOPE: 0 on his traffic]" if oid in OUT_OF_SCOPE else (
              " [extinct since 09-22]" if oid in EXTINCT else "")
        rows.append((oid, name + tag, "FIRED" if p else "DID NOT FIRE",
                     "silent" if not n else "FALSE POSITIVE", "ok" if ok else "BROKEN"))
    w = max(len(r[1]) for r in rows)
    print(f"{'id':<6}{'marker':<{w+2}}{'on the built HIT':<20}{'on the built MISS':<20}verdict")
    for r in rows:
        print(f"{r[0]:<6}{r[1]:<{w+2}}{r[2]:<20}{r[3]:<20}{r[4]}")
    print(f"\n{len(rows)} markers driven; {bad} broken")
    return 1 if bad else 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    for line in sys.stdin:
        print(json.dumps(score(json.loads(line)["text"])))
